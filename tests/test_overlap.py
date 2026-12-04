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
