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
    assert all(line.reason[i] for i, g in enumerate(line.regime) if g != 'statistical')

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
    json.dumps(res.to_dict())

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
    per_seed = []                                   # each seed's median M over its statistical bands
    for seed in range(1, 11):
        f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, mass=3.0,
                                rng=np.random.default_rng(seed))
        line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel').lines[0]
        ok = [i for i, g in enumerate(line.regime) if g == 'statistical']
        assert ok
        per_seed.append(np.nanmedian(line.M[ok]))
    assert np.median(per_seed) == pytest.approx(3.0, rel=0.3)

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
        ok = [i for i, g in enumerate(line.regime) if g == 'statistical']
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
