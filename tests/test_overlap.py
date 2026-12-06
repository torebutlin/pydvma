import numpy as np, pytest
from pydvma import datastructure as ds, options, overlap as ov

def _tf(f, H, units=None, cal=1.0):
    return ds.TfData(f, H[:, None], None, options.MySettings(fs=2*f[-1], channels=2),
                     units=units, channel_cal_factors=np.array([cal]))

def test_statistical_band_recovers_eta_and_m():
    eta = []
    for seed in range(1, 11):
        f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(seed))
        res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
        k = int(np.argmin(np.abs(res.fc - 3150)))
        eta.append(res.lines[0].eta[k] / 0.01)
        if seed == 1:
            line, m_true = res.lines[0], 0.1 * 0.01 * res.fc[k]
            assert line.regime[k] == 'statistical'
            assert line.m_lo[k] <= 1.3 * m_true and line.m_hi[k] >= 0.7 * m_true
    assert 0.85 <= np.median(eta) <= 1.15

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
    assert len(line.regime) > 0
    assert all(g in ov.REGIMES for g in line.regime)
    assert all(line.reason)                                            # 'statistical' too

def test_nonfinite_bins_dropped_and_nonuniform_axis_refused():        # Review Focus 1
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(4))
    Y[0] = 0
    clean = ov.estimate_overlap(_tf(f, Y.copy()), measurement_type='vel')
    Y[5000:5010] = np.nan                                               # 3000-3004.5 Hz
    holed = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
    k = int(np.flatnonzero((holed.f_lo <= 3002.5) & (3002.5 < holed.f_hi))[0])
    assert holed.lines[0].n_bins[k] == clean.lines[0].n_bins[k] - 10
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
    json.dumps(res.to_dict(), allow_nan=False)                   # the engine's contract
    f, Y = ov.synthetic_frf(0.05, 0.05, (500, 8000), 0.5, rng=np.random.default_rng(0))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
    line, d = res.lines[0], json.loads(json.dumps(res.to_dict(), allow_nan=False))['lines'][0]
    k = int(np.argmin(np.abs(res.fc - 3150)))                    # a lower bound: m_hi is inf
    assert np.isinf(line.m_hi[k]) and d['m_hi'][k] == 'inf'
    assert np.isnan(line.eta_decay[k]) and d['eta_decay'][k] is None
    assert d['Y_dir'][k] == [line.Y_dir[k].real, line.Y_dir[k].imag]

def test_under_resolved_band_with_fewer_than_two_peaks_is_empty():
    f, Y = ov.synthetic_frf(0.003, 0.0003, (500, 8000), 0.5, rng=np.random.default_rng(0))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', f_range=(1000, 7200)).lines[0]
    few = np.flatnonzero((line.hw_bins < 3) & (line.peak_count < 2))
    assert few.size
    assert all(line.regime[i] == 'empty' and line.reason[i].startswith('fewer than 2 peaks')
               and np.isnan(line.n[i]) for i in few)

def test_separate_by_fallback_reports_n_as_a_lower_bound():
    f, Y = ov.synthetic_frf(0.05, 0.05, (500, 8000), 0.5, rng=np.random.default_rng(0))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
    k = int(np.argmin(np.abs(res.fc - 3150)))                          # R = B/(eta*f) = 4.6
    line = res.lines[0]
    assert line.regime[k] == 'separate' and line.m_lower_bound[k]
    assert np.isinf(line.n_hi[k]) and np.isinf(line.m_hi[k]) and line.n_lo[k] < line.n[k]
    assert 'peaks may merge: n is a lower bound' in line.reason[k]

def test_default_range_holds_a_band_when_no_band_fits_above_the_resolution_limit():
    f, Y = ov.synthetic_frf(0.05, 0.002, (1, 2000), 0.5, rng=np.random.default_rng(16))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]    # fs = 3999 Hz
    assert len(line.regime) > 0
    assert all(g in ov.REGIMES for g in line.regime)
    assert all(line.reason[i] for i, g in enumerate(line.regime) if g != 'statistical')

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
    # the estimate n/(4 Re<Y>) over the bands with a variance m ('statistical' or
    # 'undecided') reads the mass; where M is shown (any regime: only where its interval
    # is within MASS_MAX_SPREAD), M, M_lo and M_hi are n, n_lo and n_hi over 4 Re<Y>
    # (unit scale 1 for (m/s)/N)
    per_seed, compared = [], 0                      # each seed's median mass over those bands
    for seed in range(1, 11):
        f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, mass=3.0,
                                rng=np.random.default_rng(seed))
        line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel').lines[0]
        ok = [i for i, g in enumerate(line.regime) if g in ('statistical', 'undecided')]
        assert ok
        per_seed.append(np.median(line.n[ok] / (4 * line.Y_dir[ok].real)))
        shown = np.isfinite(line.M)
        four_re = 4 * line.Y_dir[shown].real
        np.testing.assert_allclose(line.M[shown], line.n[shown] / four_re)
        np.testing.assert_allclose(line.M_lo[shown], line.n_lo[shown] / four_re)
        np.testing.assert_allclose(line.M_hi[shown], line.n_hi[shown] / four_re)
        compared += int(shown.sum())
    assert compared > 0                             # a shown M was compared
    assert np.median(per_seed) == pytest.approx(3.0, rel=0.3)

def test_mass_refused_with_reasons():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(8))
    assert 'Calibrate' in ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0].mass_reason
    clash = ov.estimate_overlap(_tf(f, Y, units=['(m/s²)/N']), measurement_type='vel').lines[0]
    assert 'acceleration' in clash.mass_reason and 'vel' in clash.mass_reason

def test_reim_route_agrees_with_variance_route():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(9))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    ok = [i for i, g in enumerate(line.regime) if g in ('statistical', 'undecided')]
    assert ok
    assert all(line.m_reim_lo[i] <= line.m_var_hi[i] and line.m_var_lo[i] <= line.m_reim_hi[i] for i in ok)

def _hammer_record(dc=0.0):
    """A velocity point FRF hit by a 1 ms hammer, with noise and an offset of ``dc`` times
    the response's peak: its TimeData and one-frame TF."""
    from pydvma import analysis
    fs, T = 20000.0, 2.0
    N = int(fs * T); df = 1 / T
    f, Y = ov.synthetic_frf(0.05, 0.01, (df, fs / 2 + df / 2), df, rng=np.random.default_rng(14))
    h = np.fft.irfft(np.concatenate([[0], Y]), n=N) * fs       # velocity impulse response
    t = np.arange(N) / fs; w = 1e-3                             # 1 ms raised-cosine hammer pulse
    force = np.where(t < w, 0.5 * (1 - np.cos(2 * np.pi * t / w)), 0.0)
    resp = np.convolve(force, h)[:N] / fs
    peak = np.abs(resp).max()
    resp += 1e-3 * peak * np.random.default_rng(15).standard_normal(N) + dc * peak
    td = ds.TimeData(t, np.column_stack([force, resp]), options.MySettings(fs=fs, channels=2))
    return td, analysis.calculate_tf(td, ch_in=0, window=None)

def test_noise_gate_from_time_record():
    td, tf = _hammer_record()
    res = ov.estimate_overlap(tf, measurement_type='vel', time_data=td, f_range=(300, 9000))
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

def test_under_resolved_reason_says_when_noise_cannot_be_told():
    f, Y = ov.synthetic_frf(0.05, 0.002, (1, 1500), 0.5, rng=np.random.default_rng(3))
    tf = _tf(f, Y)
    line = ov.estimate_overlap(tf, measurement_type='vel').lines[0]
    under = [i for i, g in enumerate(line.regime) if g == 'under-resolved']
    assert under and all(line.reason[i] == 'under-resolved, or noise (no time record or '
                         'coherence to tell)' for i in under)
    tf.tf_coherence = np.full((f.size, 1), 0.95)                       # averaged, above 0.8
    line = ov.estimate_overlap(tf, measurement_type='vel').lines[0]
    assert all(line.regime[i] == 'under-resolved' and line.reason[i] == 'near the resolution limit'
               for i in under)

def test_time_data_list_must_align_with_lines():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(11))
    with pytest.raises(ValueError, match='2 records for 1 lines'):
        ov.estimate_overlap(_tf(f, Y), measurement_type='vel', time_data=[None, None])

def test_kind_is_decided_on_the_bands_with_signal():
    td, tf = _hammer_record()               # noise above 2 kHz has Re Y of either sign
    for mtype in ('vel', 'auto'):
        res = ov.estimate_overlap(tf, measurement_type=mtype, time_data=td, f_range=(300, 9000))
        line = res.lines[0]
        assert line.kind == 'point' and line.measurement_type == 'vel'
        ok = [i for i, g in enumerate(line.regime) if g in ('statistical', 'undecided')]
        assert any(np.isfinite(line.m_reim[i]) for i in ok)
        k2500 = int(np.argmin(np.abs(res.fc - 2500)))   # next to the force's 2 kHz zero
        assert line.regime[k2500] == 'noise' and line.snr_db[k2500] < ov.NOISE_MARGIN_DB

def test_noise_floor_ignores_a_dc_offset_in_the_response():
    bands = {}
    for dc in (0.0, 0.1):                   # a DC-coupled channel: 10 % of the response's peak
        td, tf = _hammer_record(dc)
        res = ov.estimate_overlap(tf, measurement_type='vel', time_data=td, f_range=(300, 9000))
        bands[dc] = res.lines[0].regime
    low = [k for k, fc in enumerate(res.fc) if fc <= 1600 and bands[0.0][k] != 'noise']
    assert low and all(bands[0.1][k] != 'noise' for k in low)
    assert all(g == 'noise' for g, fc in zip(bands[0.1], res.fc) if fc > 3000)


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

def test_fitted_modes_keep_a_band_with_few_peaks_from_being_empty():     # R36
    f, Y = ov.synthetic_frf(0.003, 0.0003, (500, 8000), 0.5, rng=np.random.default_rng(0))
    kw = dict(measurement_type='vel', f_range=(1000, 7200))
    bare = ov.estimate_overlap(_tf(f, Y), **kw).lines[0]
    few = np.flatnonzero((bare.hw_bins < 3) & (bare.peak_count < 2))
    assert few.size and all(bare.regime[i] == 'empty' for i in few)
    fn = np.arange(900, 7400, 50.0)
    line = ov.estimate_overlap(_tf(f, Y), modal_data=_modal(fn, np.full(fn.size, 0.001),
                               np.ones(fn.size)), **kw).lines[0]
    assert all(line.regime[i] == 'under-resolved' and line.fit_count[i] > 0 for i in few)

def test_fit_outside_its_span_is_nan_and_alpha_needs_four_modes():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(13))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel',
                              modal_data=_modal([3000.0, 3100.0, 3200.0], [0.001] * 3, [1.0] * 3))
    line = res.lines[0]
    inside = (res.f_lo >= 3000) & (res.f_hi <= 3200)
    assert np.isnan(line.n_fit[~inside]).all() and np.isnan(line.fit_count[~inside]).all()
    assert np.isnan(line.alpha_fit) and line.alpha_fit_modes == 3

def test_fitted_modes_keep_fallback_bands_from_being_empty():            # R37
    f, Y = ov.synthetic_frf(0.003, 0.003, (500, 8000), 0.5, rng=np.random.default_rng(0))
    fn = np.arange(900, 7400, 50.0)
    md = _modal(fn, np.full(fn.size, 0.001), np.ones(fn.size))
    kw = dict(measurement_type='vel', f_range=(1000, 7200))
    line = ov.estimate_overlap(_tf(f, Y), modal_data=md, **kw).lines[0]
    few = np.flatnonzero((line.peak_count < 2) & (line.hw_bins >= 3) & (line.fit_count > 0)
                         & (line.regime != 'noise'))
    assert few.size
    assert all(line.regime[i] == 'separate' and line.n_route[i] == 'fit'
               and line.n[i] == pytest.approx(line.n_fit[i])
               and line.n_lo[i] < line.n[i] < line.n_hi[i] for i in few)

def test_under_resolved_band_with_few_peaks_takes_n_from_the_fit():      # R38
    f, Y = ov.synthetic_frf(0.003, 0.0003, (500, 8000), 0.5, rng=np.random.default_rng(0))
    fn = np.arange(900, 7400, 50.0)
    md = _modal(fn, np.full(fn.size, 0.001), np.ones(fn.size))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', f_range=(1000, 7200),
                              modal_data=md)
    line = res.lines[0]
    few = np.flatnonzero((np.array(line.regime) == 'under-resolved') & (line.peak_count < 2))
    assert few.size
    for i in few:
        assert line.n_route[i] == 'fit' and line.n[i] == pytest.approx(line.n_fit[i])
        assert line.n_lo[i] < line.n[i] < line.n_hi[i]
        assert line.m[i] == pytest.approx(line.n[i] * line.eta[i] * res.fc[i])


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

def test_pooled_messages_name_the_lines():
    mixed = _lines(2) + _lines(1, kind='point', seed=40)
    with pytest.raises(ValueError) as err:
        ov.estimate_overlap(mixed, measurement_type='vel', pooled=True)
    assert str(err.value) == ("pooled needs lines of one kind: 'line 2' are point, "
                              "'line 0', 'line 1' are transfer")
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.25, rng=np.random.default_rng(50))
    with pytest.raises(ValueError, match="one frequency axis: 'line 1' differs"):
        ov.estimate_overlap(_lines(1) + [(_tf(f, Y), 0)], measurement_type='vel', pooled=True)

def test_pooled_separate_band_counts_peaks_over_the_lines():           # R39
    lines = []
    for seed in (2, 3, 5):
        f, Y = ov.synthetic_frf(0.01, 0.002, (500, 8000), 0.2, spacing='even',
                                rng=np.random.default_rng(seed))
        lines.append((_tf(f, Y), 0))
    res = ov.estimate_overlap(lines, measurement_type='vel', pooled=True)
    k = int(np.argmin(np.abs(res.fc - 2500)))
    pool, B = res.pooled, res.f_hi[k] - res.f_lo[k]
    assert [line.regime[k] for line in res.lines] == ['separate'] * 3
    total = sum(line.peak_count[k] for line in res.lines)
    assert pool.label == 'pooled' and pool.kind == 'point'
    assert pool.regime[k] == 'separate' and pool.n_route[k] == 'peaks'
    assert pool.n[k] == pytest.approx(total / (3 * B))
    assert pool.n_lo[k] == pytest.approx((total - np.sqrt(total)) / (3 * B))
    assert pool.n_hi[k] == pytest.approx((total + np.sqrt(total)) / (3 * B))
    assert pool.m[k] == pytest.approx(pool.n[k] * pool.eta[k] * res.fc[k])
    assert pool.n[k] == pytest.approx(0.01, rel=0.35)
    assert pool.reason[k].startswith('3 of 3 lines are separate')

def test_pooled_bootstrap_interval_holds_the_pooled_m():               # R39
    res = ov.estimate_overlap(_lines(8), measurement_type='vel', pooled=True)
    pool = res.pooled
    ok = [i for i, g in enumerate(pool.regime) if g in ('statistical', 'undecided')]
    assert ok and all(pool.m_lo[i] <= pool.m[i] <= pool.m_hi[i] for i in ok)
    # the bootstrap resamples lines: copies of one line have no spread between them,
    # so from 3 lines on the interval closes on m; 2 lines keep the table's interval
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    one = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    two = ov.estimate_overlap([(_tf(f, Y), 0)] * 2, measurement_type='vel', pooled=True).pooled
    three = ov.estimate_overlap([(_tf(f, Y), 0)] * 3, measurement_type='vel', pooled=True).pooled
    ok = [i for i, g in enumerate(one.regime)
          if g in ('statistical', 'undecided') and np.isfinite(one.m_hi[i])]
    assert ok
    for i in ok:
        assert two.m[i] == pytest.approx(one.m[i]) and three.m[i] == pytest.approx(one.m[i])
        assert two.m_lo[i] == pytest.approx(one.m_lo[i]) and two.m_hi[i] == pytest.approx(one.m_hi[i])
        assert three.m_lo[i] == pytest.approx(three.m[i]) == pytest.approx(three.m_hi[i])

def test_pooled_transfer_reads_the_median_r():                          # R40
    res = ov.estimate_overlap(_lines(8), measurement_type='vel', pooled=True)
    pool = res.pooled
    k = int(np.argmin(np.abs(res.fc - 2000)))
    assert pool.regime[k] == 'statistical'
    assert pool.r[k] == np.median([line.r[k] for line in res.lines])
    assert pool.m_lo[k] <= 2.0 <= pool.m_hi[k]              # true m = n*eta*f_c = 0.1*0.01*2000
    for i, g in enumerate(pool.regime):          # an open 84th percentile is a lower bound
        if g in ('statistical', 'undecided') and np.isinf(pool.m_hi[i]):
            assert pool.m_lower_bound[i]

def test_pooled_under_resolved_band_counts_peaks():                     # fix round 1
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 4.0, rng=np.random.default_rng(2))
    one = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    res = ov.estimate_overlap([(_tf(f, Y), 0)] * 3, measurement_type='vel', pooled=True)
    pool = res.pooled
    coarse = [i for i, g in enumerate(one.regime) if g == 'under-resolved']
    assert coarse
    for i in coarse:
        total, B = 3 * one.peak_count[i], res.f_hi[i] - res.f_lo[i]
        assert pool.regime[i] == 'under-resolved' and pool.n_route[i] == one.n_route[i] == 'peaks'
        assert pool.n[i] == pytest.approx(one.n[i])
        assert pool.n_lo[i] == pytest.approx((total - np.sqrt(total)) / (3 * B))
        assert pool.n_hi[i] == pytest.approx((total + np.sqrt(total)) / (3 * B))
        assert np.isfinite(pool.m[i]) and pool.m[i] == pytest.approx(one.m[i])
        assert pool.eta[i] == pytest.approx(one.eta[i])
        assert np.isnan(pool.eta_lo[i]) and np.isnan(pool.eta_hi[i])

def test_evidence_for_pooled():
    fn = np.arange(600, 7900, 10.0)
    md = _modal(fn, np.full(fn.size, 0.005), np.ones(fn.size))
    lines = _lines(3, kind='point')
    res = ov.estimate_overlap(lines, measurement_type='vel', pooled=True, modal_data=md)
    k = res.pooled.regime.index('statistical')
    ev = ov.evidence(res, k, 'pooled')
    each = [ov.evidence(res, k, i) for i in range(3)]
    L = min(e['rho'].size for e in each)
    weights = [res.lines[i].n_bins[k] for i in range(3)]
    assert np.allclose(ev['rho'], np.average([e['rho'][:L] for e in each], axis=0, weights=weights))
    assert ev['lags_hz'].shape == ev['rho_fit'].shape == ev['rho'].shape
    assert ev['w_hz'] == pytest.approx(res.pooled.hw_bins[k] * 0.5)
    assert ev['peaks'].dtype.kind == 'i' and ev['peaks'].size == 0
    i0, i1 = res._inputs['lines'][0]['rows'][k]
    power = np.mean([np.abs(tf.tf_data[i0:i1, 0]) ** 2 for tf, _ in lines], axis=0)
    assert np.allclose(ev['mag_db'], 10 * np.log10(power))
    assert np.array_equal(ev['f'], lines[0][0].freq_axis[i0:i1])
    assert np.array_equal(ev['fit_fn'], fn[(fn >= res.f_lo[k]) & (fn < res.f_hi[k])])
    assert ev['stat'] == res.pooled.r[k] and ev['regime'] == 'statistical'
    assert ev['m'] == res.pooled.m[k] and ev['m_lo'] <= ev['m'] <= ev['m_hi']

def test_evidence_curve_and_peaks_match_the_band():
    res = ov.estimate_overlap(_lines(1, kind='point'), measurement_type='vel')
    line = res.lines[0]
    for k in [i for i, g in enumerate(line.regime) if g in ('statistical', 'undecided')]:
        ev = ov.evidence(res, k)
        curve, m = ev['curve'], ev['m']
        assert ev['stat'] == line.r[k] and ev['m'] == line.m_var[k]
        assert curve['med'].shape == curve['lo'].shape == curve['hi'].shape == curve['m_grid'].shape
        assert np.all(curve['lo'] <= curve['med']) and np.all(curve['med'] <= curve['hi'])
        if not ev['lower_bound']:
            j = int(np.searchsorted(curve['m_grid'], m)) - 1       # the read-off lies on the median
            assert curve['med'][j] >= ev['stat'] >= curve['med'][j + 1]
        assert ev['peaks'].size == line.peak_count[k] and ev['f'].shape == ev['mag_db'].shape
        assert np.all(ev['peaks'] < ev['f'].size)
        assert res.f_lo[k] <= ev['f'][0] and ev['f'][-1] < res.f_hi[k]

def test_evidence_of_a_band_without_an_inversion_has_every_key():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 12000), 0.5, rng=np.random.default_rng(10))
    tf = _tf(f, Y); tf.tf_coherence = np.where(f[:, None] > 6000, 0.3, 0.99)
    res = ov.estimate_overlap([(tf, 0)] * 2, measurement_type='vel', pooled=True)
    k = res.lines[0].regime.index('noise')
    full = ov.evidence(res, res.lines[0].regime.index('statistical'))
    for ev in (ov.evidence(res, k), ov.evidence(res, k, 'pooled')):
        assert set(ev) == set(full) and set(ev['curve']) == set(full['curve'])
        assert np.isnan(ev['curve']['med']).all()
        assert ev['curve']['med'].shape == ev['curve']['m_grid'].shape
        assert ev['regime'] == 'noise' and 'coherence below 0.8' in ev['reason']
    assert res.pooled.reason[k] == '2 of 2 lines are noise; coherence below 0.8'
    assert ov.evidence(res, k, 'pooled')['lags_hz'].size == 0

def test_evidence_refuses_an_unknown_band_or_line():
    res = ov.estimate_overlap(_lines(2), measurement_type='vel')
    with pytest.raises(IndexError, match='band_index'):
        ov.evidence(res, res.fc.size)
    with pytest.raises(IndexError, match='band_index'):
        ov.evidence(res, -1)
    with pytest.raises(ValueError, match="0 to 1, got 2"):
        ov.evidence(res, 0, 2)
    with pytest.raises(ValueError, match="pooled=True"):
        ov.evidence(res, 0, 'pooled')

def test_line_labels_name_the_test_and_the_column():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    plate = ds.TfData(f, np.column_stack([Y, Y]), None, options.MySettings(fs=2 * f[-1], channels=3),
                      test_name='plate')
    res = ov.estimate_overlap([(plate, 0), (plate, 1), (_tf(f, Y), 0)], measurement_type='vel',
                              pooled=True)
    assert [line.label for line in res.lines] == ['plate ch0', 'plate ch1', 'line 2']
    assert res.pooled.label == 'pooled'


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


def test_band_decay_pooled_is_median_of_trusted_members():
    f, Y = ov.synthetic_frf(0.1, 0.01, (200, 8000), 0.5, rng=np.random.default_rng(30))
    tf = _tf(f, Y)
    res = ov.estimate_overlap([(tf, 0), (tf, 0), (tf, 0)], measurement_type='vel',
                              band_decay=True, pooled=True)
    one = res.lines[0]
    assert one.eta_decay_trusted.any()
    np.testing.assert_array_equal(res.pooled.eta_decay_trusted, one.eta_decay_trusted)
    np.testing.assert_allclose(res.pooled.eta_decay[one.eta_decay_trusted],
                               one.eta_decay[one.eta_decay_trusted])


def _band_frf(m, R, bins_per_width, seed):
    """A point mobility around the 3150 Hz third-octave band with overlap m, R half-power
    widths per band and the given bins per half-power width: ``(f, Y, f_range, eta, df)``,
    ``f_range`` holding that one band."""
    f_lo, f_hi = 2818.382931264454, 3548.1338923357544
    eta = (f_hi - f_lo) / (R * 3150)
    df = eta * 3150 / bins_per_width
    f_range = (0.8 * f_lo, 1.2 * f_hi)
    f, Y = ov.synthetic_frf(m / (eta * 3150), eta, f_range, df, rng=np.random.default_rng(seed))
    return f, Y, f_range, eta, df

def _band_3150(m, R, bins_per_width, seed):
    """A point FRF around the 3150 Hz third-octave band with overlap m, R half-power
    widths per band and the given bins per half-power width, read as velocity."""
    f, Y, f_range, eta, df = _band_frf(m, R, bins_per_width, seed)
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', frf_kind='point', f_range=f_range)
    return res, eta, df

def test_resolution_gate_judges_the_raw_width():                        # R50
    # R = 10 at 6 bins per half-power width: the finite band biases the raw width
    # low (w_est/w_true ~ 0.35), so it reads ~2 bins and the gate flags the band
    runs = [_band_3150(10, 10, 6, seed) for seed in range(10)]
    under = [(res, df) for res, _, df in runs if res.lines[0].regime[0] == 'under-resolved']
    assert len(under) > len(runs) / 2
    for res, df in under:
        line = res.lines[0]
        assert line.hw_bins[0] < ov.UNDER_RESOLVED_BINS
        assert line.eta[0] == pytest.approx(line.hw_bins[0] * df / res.fc[0])   # raw w/f_c

def test_unresolved_bands_do_not_leak_into_statistical():               # R50
    # at 1.5 bins per half-power width the coarse grid inflates the raw width; a band
    # passed on a corrected width would read eta several times too high
    for R in (30, 50):
        regimes = [_band_3150(3, R, 1.5, seed)[0].lines[0].regime[0] for seed in range(20)]
        assert 'statistical' not in regimes, (R, regimes)

def test_band_at_one_and_a_half_bins_per_width_is_under_resolved():     # R45, R50
    res, eta, df = _band_3150(10, 100, 1.5, 1)
    line = res.lines[0]
    assert line.regime[0] == 'under-resolved'
    assert line.eta[0] == pytest.approx(line.hw_bins[0] * df / res.fc[0])   # raw w/f_c
    assert np.isnan(line.eta_lo[0]) and np.isnan(line.eta_hi[0])


def test_constant_fill_is_dropped_before_the_kind_vote():               # R59
    # a point FRF whose top holds the constant -1 + 0j from 5 kHz: the fill votes
    # Re Y < 0 and, read as data, classes the line transfer and the clean bands with it
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    filled = Y.copy()
    filled[f >= 5000] = -1 + 0j
    kw = dict(measurement_type='vel', f_range=(1700, 7900))
    res = ov.estimate_overlap(_tf(f, Y), **kw)
    clean, line = res.lines[0], ov.estimate_overlap(_tf(f, filled), **kw).lines[0]
    assert line.kind == clean.kind == 'point' and not line.polarity_flipped
    below = [k for k in range(res.fc.size) if res.f_hi[k] <= 5000]
    above = [k for k in range(res.fc.size) if res.f_hi[k] > 5000]
    assert len(below) >= 3 and above
    for k in below:
        assert line.regime[k] == clean.regime[k] == 'statistical'
        assert line.m[k] == pytest.approx(clean.m[k], rel=0.05)
        assert 'fill' not in line.reason[k]
    for k in above:
        assert 'constant values (a fill), not data' in line.reason[k]
    lost = [k for k in above if res.f_lo[k] >= 5000]          # every bin is fill
    assert lost and all(line.regime[k] == 'empty' and line.n_bins[k] == 0 for k in lost)
    assert ov.CONSTANT_RUN_BINS == 100


def test_statistical_bands_say_where_m_comes_from():                    # report finding 9
    lower = 0
    for kind, stat in (('point', 'm from the variance of Re Y'),
                       ('transfer', 'm from the variance of |Y|^2')):
        res = ov.estimate_overlap(_lines(1, kind=kind), measurement_type='vel', frf_kind=kind)
        line = res.lines[0]
        ok = [k for k, g in enumerate(line.regime) if g in ('statistical', 'undecided')]
        assert ok and all(line.reason[k].startswith(stat) for k in ok)
        for k in ok:
            assert ('lower bound' in line.reason[k]) == bool(line.m_lower_bound[k])
            lower += bool(line.m_lower_bound[k])
    assert lower                                    # the transfer line's top bands
    pool = ov.estimate_overlap(_lines(3), measurement_type='vel', pooled=True).pooled
    ok = [k for k, g in enumerate(pool.regime) if g in ('statistical', 'undecided')]
    assert ok and all(pool.reason[k].split('; ')[1].startswith('m from the median over the lines')
                      and pool.reason[k].split('; ')[0].endswith(
                          ('of 3 lines are statistical', 'of 3 lines are statistical or undecided'))
                      for k in ok)

def test_statistical_band_near_the_resolution_limit_is_flagged():      # R56
    # m = 3, R = 30 at 6 bins per half-power width: the bands that pass the raw gate are
    # those whose raw width read high, and eta reads high there; the values are kept
    seen = 0
    for seed in range(8):
        res, eta, df = _band_3150(3, 30, 6, seed)
        line = res.lines[0]
        if line.regime[0] not in ('statistical', 'undecided'):
            continue
        assert np.isfinite(line.m[0]) and np.isfinite(line.eta[0])
        caution = 'near the resolution limit' in line.reason[0]
        assert caution == (line.hw_bins[0] < ov.HW_GEN)            # the rule: raw width < 6 bins
        if caution:
            seen += 1
            assert line.reason[0].endswith('the loss factor may read high')
    assert seen
    res, eta, df = _band_3150(3, 30, 12, 0)          # 12 bins: no caution
    assert res.lines[0].regime[0] == 'statistical' and res.lines[0].hw_bins[0] >= 6
    assert 'resolution' not in res.lines[0].reason[0]

def _axis_bins(f, lo, hi):
    return int(np.searchsorted(f, hi, side='left') - np.searchsorted(f, lo, side='left'))

def test_default_range_starts_at_the_lowest_band_holding_min_band_bins():   # R57
    # an instrument file's 1.22 Hz axis: the old floor, 3000*df, was 3.7 kHz
    f, Y = ov.synthetic_frf(0.1, 0.01, (1.22, 6000), 1.22, rng=np.random.default_rng(1))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
    lo, hi = res.settings['f_range']
    assert lo == res.f_lo[0] and hi == pytest.approx(0.45 * 2 * f[-1])
    assert res.fc[0] == pytest.approx(199.5, rel=1e-3)          # the 200 Hz band: 37 bins
    assert _axis_bins(f, res.f_lo[0], res.f_hi[0]) >= ov.MIN_BAND_BINS
    below = ov.acoustics.band_table('third-octave', 0.0, res.f_lo[0])
    assert _axis_bins(f, below['lower'][-1], below['upper'][-1]) < ov.MIN_BAND_BINS
    # several lines: the finest axis sets the floor, the highest 0.45*fs the top
    g, Z = ov.synthetic_frf(0.1, 0.01, (0.61, 9000), 0.61, rng=np.random.default_rng(2))
    two = ov.estimate_overlap([(_tf(f, Y), 0), (_tf(g, Z), 0)], measurement_type='vel')
    assert two.fc[0] == pytest.approx(100.0, rel=1e-3)          # 0.61 Hz: the 100 Hz band
    assert two.settings['f_range'][1] == pytest.approx(0.45 * 2 * g[-1])
    octave = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', bands='octave')
    assert octave.fc[0] == pytest.approx(63.1, rel=1e-3)        # 44.7-89.1 Hz: 36 bins

def test_default_range_when_no_band_holds_min_band_bins():
    # a 10 Hz axis to 190 Hz: no band below 0.45*fs holds 32 bins, so the range starts at
    # the first positive bin and every band is 'empty' for too few bins
    f, Y = ov.synthetic_frf(0.05, 0.05, (10, 190), 10.0, rng=np.random.default_rng(3))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    assert line.regime and all(g == 'empty' for g in line.regime)
    assert all(r.startswith('too few bins') for r in line.reason)

def test_auto_type_falls_back_to_the_given_type_for_transfer_frfs():   # R58
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, kind='transfer',
                            rng=np.random.default_rng(7))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='auto').lines[0]
    assert line.suggested_type is None and line.measurement_type == 'acc'      # the default
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='auto', fallback_type='vel')
    assert res.lines[0].measurement_type == 'vel' and res.lines[0].kind == 'transfer'
    assert res.settings['fallback_type'] == 'vel'
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(5))
    point = ov.estimate_overlap(_tf(f, Y), measurement_type='auto', fallback_type='dsp').lines[0]
    assert point.measurement_type == 'vel' and point.kind == 'point'     # suggested wins
    given = ov.estimate_overlap(_tf(f, Y), measurement_type='dsp', fallback_type='vel').lines[0]
    assert given.measurement_type == 'dsp'                               # only 'auto' falls back
    for bad in ('auto', 'velocity', None):
        with pytest.raises(ValueError, match='fallback_type'):
            ov.estimate_overlap(_tf(f, Y), measurement_type='auto', fallback_type=bad)


def test_lines_and_channels_are_checked():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    tf = _tf(f, Y)
    one = ov.estimate_overlap((tf, 0), measurement_type='vel')       # a bare (TfData, channel)
    assert len(one.lines) == 1
    assert one.lines[0].m == pytest.approx(ov.estimate_overlap(tf, measurement_type='vel').lines[0].m,
                                           nan_ok=True)
    for ch in (1, -1):
        for arg in ((tf,), ([(tf, ch)],)):
            with pytest.raises(ValueError, match=f'channel {ch} is not a column'):
                ov.estimate_overlap(*arg, channel=ch, measurement_type='vel')
    with pytest.raises(TypeError, match='line 1 is int'):
        ov.estimate_overlap([tf, 0], measurement_type='vel')
    with pytest.raises(TypeError, match='channel must be an integer'):
        ov.estimate_overlap([(tf, 0.5)], measurement_type='vel')

def test_coherence_and_time_record_are_checked():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    tf = _tf(f, Y)
    tf.tf_coherence = np.full((f.size - 10, 1), 0.5)
    with pytest.raises(ValueError, match=f'coherence .* has {f.size - 10} bins for {f.size}'):
        ov.estimate_overlap(tf, measurement_type='vel')
    tf.tf_coherence = None
    with pytest.raises(TypeError, match='time_data'):
        ov.estimate_overlap(tf, measurement_type='vel', time_data=np.zeros((100, 2)))
    td, htf = _hammer_record()
    td.time_data = td.time_data[:1]
    with pytest.raises(ValueError, match='samples'):
        ov.estimate_overlap(htf, measurement_type='vel', time_data=td)

def test_alpha_and_f_range_are_checked_up_front():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    tf = _tf(f, Y)
    for spacing, alpha in (('wl', 1.0), ('wl', 0.5), ('even', 1.0), ('wl', float('nan')),
                           ('random', 0.0), ('wl', float('inf'))):
        with pytest.raises(ValueError, match='alpha'):
            ov.estimate_overlap(tf, measurement_type='vel', spacing=spacing, alpha=alpha)
    assert ov.estimate_overlap(tf, measurement_type='vel', spacing='random', alpha=0.5).lines
    with pytest.raises(ValueError, match='no whole third-octave band'):
        ov.estimate_overlap(tf, measurement_type='vel', f_range=(1000, 1100))
    for bad in ((2000, 1000), (1000, 1000), (float('nan'), 2000)):
        with pytest.raises(ValueError, match='f_lo < f_hi'):
            ov.estimate_overlap(tf, measurement_type='vel', f_range=bad)
    g = np.array([0.0, 1.0])                         # a default range with no whole band
    with pytest.raises(ValueError, match='default f_range .* no whole'):
        ov.estimate_overlap(_tf(g, np.array([1 + 1j, 1 + 1j])), measurement_type='vel')

def test_empty_modal_data_is_no_fitted_modes():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', modal_data=ds.ModalData()).lines[0]
    assert np.isnan(line.n_fit).all() and line.alpha_fit_modes == 0
    bare = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    assert line.regime == bare.regime

def test_every_nan_mass_has_a_reason():
    # a transfer FRF forced to 'point' has bands where Re<Y> is not positive
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, kind='transfer',
                            rng=np.random.default_rng(3))
    line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel',
                               frf_kind='point').lines[0]
    assert line.mass_reason == '' and np.isfinite(line.M).any()
    no_mass = [k for k in range(line.M.size) if np.isnan(line.M[k])]
    with_n = [k for k in no_mass if np.isfinite(line.n[k])]
    assert with_n and all('no mass: Re<Y> is not positive' in line.reason[k] for k in with_n)
    assert all(line.regime[k] in ('empty', 'noise') for k in no_mass if k not in with_n)
    # no band with a density: the line says so
    f, Y = ov.synthetic_frf(0.05, 0.05, (10, 190), 10.0, rng=np.random.default_rng(3))
    line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel').lines[0]
    assert np.isnan(line.M).all() and line.mass_reason == 'no band has a modal density n'

def test_pooled_statistics_skip_a_nan_member():
    from dataclasses import replace
    res = ov.estimate_overlap(_lines(3), measurement_type='vel')
    k = res.lines[0].regime.index('statistical')
    stats = [d['stats'][k] for d in res._inputs['lines']]
    holed = [replace(stats[0], r=float('nan'), rho=np.where(np.arange(stats[0].rho.size) == 2,
                                                            np.nan, stats[0].rho))] + stats[1:]
    pooled = ov._mean_stats(holed)
    assert pooled.r == pytest.approx(np.median([st.r for st in stats[1:]]))
    assert np.isfinite(pooled.rho).all() and np.isfinite(pooled.w_hz)


TOP_REASON = ('noise, no modes, or a high overlap: m reads at the top of the tables (30) '
              'and there is no time record or coherence to tell')

def test_top_of_the_tables_without_a_noise_reference_is_noise():         # R67
    # m = 100 at R = 30: the variance reads at the top of the tables (a lower bound at
    # m = 30), as noise or a smooth, mode-free stretch would; with no time record and no
    # coherence nothing tells them apart, so the band is 'noise' with the reading kept
    f, Y, f_range, _, _ = _band_frf(100, 30, 12, 1)
    tf = _tf(f, Y)
    kw = dict(measurement_type='vel', frf_kind='point', f_range=f_range)
    top = ov.load_tables()['m_grid'][-1]
    line = ov.estimate_overlap(tf, **kw).lines[0]
    assert line.regime[0] == 'noise' and line.reason[0] == TOP_REASON
    assert line.m_var[0] == top and np.isinf(line.m_var_hi[0]) and np.isfinite(line.m_var_lo[0])
    assert np.isfinite(line.n_var[0]) and np.isfinite(line.r[0])
    for name in ('eta', 'eta_lo', 'eta_hi', 'm', 'm_lo', 'm_hi', 'n', 'n_lo', 'n_hi', 'M', 'm_reim'):
        assert np.isnan(getattr(line, name)[0]), name
    assert line.m_route[0] == line.n_route[0] == '' and not line.m_lower_bound[0]
    pool = ov.estimate_overlap([(tf, 0)] * 3, pooled=True, **kw).pooled
    assert pool.regime[0] == 'noise' and pool.reason[0] == f'3 of 3 lines are noise; {TOP_REASON}'
    # a usable coherence is a noise reference: the band stays 'statistical', a lower bound
    tf.tf_coherence = np.full((f.size, 1), 0.95)
    line = ov.estimate_overlap(tf, **kw).lines[0]
    assert line.regime[0] == 'statistical' and line.m_lower_bound[0] and line.m[0] == top
    pool = ov.estimate_overlap([(tf, 0)] * 3, pooled=True, **kw).pooled
    assert pool.regime[0] == 'statistical' and pool.m_lower_bound[0]
    # pooled: two lines read just below the top, one at it; the median over the three
    # reads at the top, so with no reference the pooled band is 'noise' too
    tfs = [_tf(*_band_frf(100, 20, 12, seed)[:2]) for seed in range(3)]
    res = ov.estimate_overlap([(t, 0) for t in tfs], pooled=True, **kw)
    assert [line.regime[0] for line in res.lines] == ['noise', 'statistical', 'statistical']
    pool = res.pooled
    assert pool.regime[0] == 'noise' and pool.reason[0] == f'2 of 3 lines are statistical; {TOP_REASON}'
    assert pool.m_var[0] == top and np.isnan(pool.m[0]) and np.isnan(pool.eta[0])
    # no loss factor, so no curve: evidence's lower_bound is False for the 'noise' line
    # and the pool alike, though the pool's median inversion read a lower bound
    assert res._inputs['pooled_lower_bound'][0]
    assert not ov.evidence(res, 0, 0)['lower_bound'] and not ov.evidence(res, 0, 'pooled')['lower_bound']
    for t in tfs:
        t.tf_coherence = np.full((t.freq_axis.size, 1), 0.95)
    pool = ov.estimate_overlap([(t, 0) for t in tfs], pooled=True, **kw).pooled
    assert pool.regime[0] == 'statistical' and pool.m[0] == top

def test_statistical_band_whose_interval_reaches_below_separate_m_is_undecided():   # R68, R69
    # m = 0.7 at R = 10: the variance's 16-84 % interval often reaches m = 0, so the band
    # could be anything from separate peaks to overlapping ones; the values are kept
    undecided = []
    for seed in range(8):
        f, Y, f_range, _, _ = _band_frf(0.7, 10, 12, seed)
        line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', frf_kind='point',
                                   f_range=f_range).lines[0]
        if line.regime[0] == 'statistical':
            assert line.m_lo[0] >= ov.SEPARATE_M
        if line.regime[0] != 'undecided':
            continue
        undecided.append((f, Y, f_range))
        m, lo, hi = line.m[0], line.m_lo[0], line.m_hi[0]
        assert lo < ov.SEPARATE_M and lo <= m <= hi
        for name in ('m', 'n', 'n_lo', 'n_hi', 'eta', 'eta_lo', 'eta_hi', 'm_var', 'n_var'):
            assert np.isfinite(getattr(line, name)[0]), name
        assert line.m[0] == line.m_var[0] and line.m_route[0] == line.n_route[0] == 'variance'
        assert line.reason[0].startswith(
            f"m from the variance of Re Y; undecided: the overlap's interval reaches below 0.5 "
            f"(m {m:.2g}, 16–84 % {lo:.2g}–{hi:.2g}), so the peaks may be separate")
    assert undecided
    # pooled: an 'undecided' line votes as 'statistical', and the pooled band is labelled
    # by the same rule on its own interval
    f, Y, f_range = undecided[0]
    kw = dict(measurement_type='vel', frf_kind='point', f_range=f_range, pooled=True)
    two = ov.estimate_overlap([(_tf(f, Y), 0)] * 2, **kw).pooled
    three = ov.estimate_overlap([(_tf(f, Y), 0)] * 3, **kw).pooled
    for pool, n in ((two, 2), (three, 3)):
        assert pool.reason[0].startswith(f'{n} of {n} lines are statistical or undecided; m from')
        assert np.isfinite(pool.m[0]) and np.isfinite(pool.n[0]) and np.isfinite(pool.eta[0])
    assert two.regime[0] == 'undecided' and two.m_lo[0] < ov.SEPARATE_M    # the tables' interval
    assert three.regime[0] == 'statistical'      # copies: the bootstrap closes the interval on m
    assert three.m_lo[0] == three.m[0] >= ov.SEPARATE_M

def test_mass_with_an_interval_wider_than_four_is_not_shown():            # R70
    wide = shown_any = 0
    for seed in range(1, 6):          # the calibrated point case of test_mass_from_calibrated_point_frf
        f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, mass=3.0,
                                rng=np.random.default_rng(seed))
        line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel').lines[0]
        shown = np.isfinite(line.M)
        assert np.all(line.M_lo[shown] > 0)
        assert np.all(line.M_hi[shown] / line.M_lo[shown] <= ov.MASS_MAX_SPREAD)
        for k in np.flatnonzero(np.isfinite(line.n) & ~shown):
            assert 'mass not shown: its interval' in line.reason[k] or 'no mass:' in line.reason[k]
            wide += 'mass not shown: its interval' in line.reason[k]
            assert np.isnan(line.M_lo[k]) and np.isnan(line.M_hi[k])
        shown_any += shown.any()
        assert line.mass_reason == ('' if shown.any() else "no band's mass interval is within ×4")
    assert wide and shown_any
    # one band whose overlap interval reaches 0: the mass interval reaches 0 kg
    f, Y, f_range, _, _ = _band_frf(0.7, 10, 12, 1)
    line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel',
                               frf_kind='point', f_range=f_range).lines[0]
    assert np.isfinite(line.n[0]) and line.n_lo[0] == 0 and line.Y_dir[0].real > 0
    hi = line.n_hi[0] / (4 * line.Y_dir[0].real)
    assert np.isnan(line.M).all() and np.isnan(line.M_lo).all() and np.isnan(line.M_hi).all()
    assert line.reason[0].endswith(f'mass not shown: its interval 0–{hi:.2g} kg is wider than ×4')
    assert line.mass_reason == "no band's mass interval is within ×4"
    assert ov.MASS_MAX_SPREAD == 4.0

def test_mass_with_an_unknown_end_says_so():
    # a NaN eta_hi leaves n_lo NaN while n is finite: the mass is hidden and its
    # reason names the unknown end rather than printing nan
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, mass=3.0, rng=np.random.default_rng(1))
    line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel').lines[0]
    k = int(np.flatnonzero(np.isfinite(line.M))[0])
    before = line.reason[k]
    line.n_lo[k] = np.nan
    ov._fill_mass(line, '(m/s)/N')
    assert np.isnan(line.M[k]) and np.isnan(line.M_lo[k]) and np.isnan(line.M_hi[k])
    note = 'mass not shown: its interval has an unknown end'
    assert line.reason[k] == (f'{before}; {note}' if before else note)

def test_kind_between_point_and_transfer_is_flagged_undecided():          # R71
    import json
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    quarter = Y.copy()
    quarter[::4] = -np.conj(quarter[::4])                  # Re Y < 0 on a quarter of the bins
    half = Y.copy()
    half[::2] = -np.conj(half[::2])

    def run(Z, **kw):
        return ov.estimate_overlap(_tf(f, Z, units=['(m/s)/N']), measurement_type='vel', **kw)

    res = run(quarter)
    line = res.lines[0]
    assert line.kind == 'transfer' and line.kind_fraction == pytest.approx(0.75, abs=0.01)
    assert line.kind_undecided
    assert line.mass_reason == ('kind undecided (0.75 of bins have Re Y > 0; a point FRF needs '
                                "0.9): read as transfer; pass frf_kind='point' if it is a point FRF")
    as_transfer = run(quarter, frf_kind='transfer').lines[0]   # the computation is unchanged
    assert line.regime == as_transfer.regime and not as_transfer.kind_undecided
    np.testing.assert_array_equal(line.m, as_transfer.m)
    assert json.loads(json.dumps(res.to_dict(), allow_nan=False))['lines'][0]['kind_undecided'] is True
    assert not run(quarter, frf_kind='point').lines[0].kind_undecided      # forced: never
    mixed = run(half).lines[0]
    assert mixed.kind == 'transfer' and not mixed.kind_undecided
    assert mixed.kind_fraction == pytest.approx(0.5, abs=0.01) and mixed.mass_reason == 'not a point FRF'
    reversed_ = run(-quarter).lines[0]                     # a reversed point FRF at 0.25
    assert reversed_.kind == 'transfer' and reversed_.kind_undecided
    assert reversed_.mass_reason.startswith('kind undecided (0.25 of bins have Re Y > 0')
    pool = ov.estimate_overlap([(_tf(f, quarter, units=['(m/s)/N']), 0),
                                (_tf(f, half, units=['(m/s)/N']), 0)],
                               measurement_type='vel', pooled=True).pooled
    assert pool.kind == 'transfer' and pool.kind_undecided
    assert pool.mass_reason == ("kind undecided in 1 of 2 lines: read as transfer; pass "
                                "frf_kind='point' if they are point FRFs")
    assert ov.KIND_UNDECIDED_FRACTION == 0.6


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
