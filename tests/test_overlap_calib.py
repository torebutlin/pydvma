import importlib.util, sys
import math, numpy as np, pytest
from pathlib import Path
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


# --- beyond the brief: round trip, edges, alpha, filled cells, bias ---

def _r(m):
    return 2.0 / (math.pi * m) + 0.01


def test_write_module_round_trips_through_import(tmp_path, monkeypatch):
    t = _fake(_r)
    tab = t['tables']['point|wl|octave'] = {k: [[list(row) for row in q] for q in v]
                                           for k, v in t['tables']['point|wl|octave'].items()}
    tab['w'][0][0][0] = float('nan')
    tab['w'][2][1][2] = float('inf')
    tab['w_nan'] = [[0.25] * 3 for _ in t['m_grid']]
    t['filled'] = [[12, 2]]
    t['elapsed_s'] = 12.5
    path = tmp_path / '_tables_written.py'
    cal.write_module(t, str(path), notes='half-run agreement: 3 %')
    spec = importlib.util.spec_from_file_location('_tables_written', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for text in ('13 m values', '3 R values', 'trials per cell: 1', 'seed: 0',
                 '12.5 s', 'half-run agreement: 3 %'):
        assert text in mod.__doc__
    monkeypatch.setitem(sys.modules, 'pydvma._overlap_tables', mod)
    back = cal.load_tables()
    want = {k: t[k] for k in ('version', 'm_grid', 'R_grid', 'trials', 'seed', 'tables', 'filled')}
    np.testing.assert_equal(back, want)          # NaN-aware, exact
    assert math.isinf(back['tables']['point|wl|octave']['w'][2][1][2])


def test_inversion_edges():
    t = _fake(_r)
    kw = dict(which='r', kind='point', spacing='wl', bands='octave', tables=t)
    above = cal.invert_m(10.0, 50.0, **kw)            # above every curve
    assert above.m == t['m_grid'][0] and above.hi == t['m_grid'][0] and above.lo == 0.0
    assert not above.in_domain and not above.lower_bound
    below = cal.invert_m(0.001, 50.0, **kw)           # below every curve
    assert below.lower_bound and below.m == below.lo == t['m_grid'][-1]
    assert math.isinf(below.hi) and below.in_domain
    inside = cal.invert_m(_r(1.5), 50.0, **kw)
    for R in (2.0, 5000.0):                           # R clamped to the grid edge
        out = cal.invert_m(_r(1.5), R, **kw)
        assert not out.in_domain and out.m == pytest.approx(inside.m)
    with pytest.raises(ValueError, match='transfer'):
        cal.invert_m(1.0, 50.0, which='s', kind='transfer', spacing='wl', bands='octave',
                     tables=t)


def test_noisy_curve_inverts_monotonically():
    t = _fake(_r)
    tab = t['tables']['point|wl|octave'] = {k: [[list(row) for row in q] for q in v]
                                           for k, v in t['tables']['point|wl|octave'].items()}
    for q in range(3):                                # a bump: r rises again at m index 7
        tab['r'][q][7] = [tab['r'][q][5][0]] * 3
    for stat in np.geomspace(_r(30) * 1.2, _r(0.1) * 0.8, 25):
        inv = cal.invert_m(stat, 50.0, which='r', kind='point', spacing='wl', bands='octave',
                           tables=t)
        assert inv.lo <= inv.m <= inv.hi


def test_alpha_rescales_around_the_large_m_value():
    t = _fake(_r)
    k = cal.alpha_scale(2.25, 'wl')
    stat = _r(30) + (_r(1.5) - _r(30)) * k
    inv = cal.invert_m(stat, 50.0, which='r', kind='point', spacing='wl', bands='octave',
                       alpha=2.25, tables=t)
    assert inv.m == pytest.approx(1.5, rel=0.02)


def test_eta_bias_reads_the_width_table():
    t = _fake(lambda m: 1.0)
    kw = dict(kind='point', spacing='wl', bands='octave', tables=t)
    assert cal.eta_bias(1.0, 50.0, **kw) == pytest.approx((0.95, 1.0, 1.05))
    assert cal.eta_bias(0.0, 1e6, **kw) == pytest.approx((0.95, 1.0, 1.05))   # clamped


def test_cells_over_the_mode_cap_are_copied(monkeypatch):
    monkeypatch.setattr(cal, 'N_MAX_MODES', 10)       # m*R = 20 at R = 40 is over the cap
    t = cal.generate_tables([0.5], [10.0, 40.0], kinds=('point',), spacings=('wl',),
                            bands=('octave',), trials=2, seed=3)
    assert t['filled'] == [[0, 1]]
    tab = t['tables']['point|wl|octave']
    for name in ('r', 's', 'w'):
        for q in tab[name]:
            np.testing.assert_equal(q[0][1], q[0][0])   # NaN-aware
    assert tab['w_nan'][0][1] == tab['w_nan'][0][0] and 0.0 <= tab['w_nan'][0][0] <= 1.0


def test_simulated_axis_holds_every_band_rows_window():
    # the sliding window of a band row reaches f*sqrt(ratio): the axis must cover it
    for band, edges in (('octave', (0.7, math.sqrt(2))), ('third-octave', (0.7, 1.3))):
        ratio, f_lo, f_hi, *_, f_range = cal._cell_geometry(band, 1.0, 50.0)
        assert f_range == pytest.approx((edges[0] * f_lo, edges[1] * f_hi))
        assert f_range[0] <= f_lo / math.sqrt(ratio) * (1 + 1e-12)
        assert f_range[1] >= f_hi * math.sqrt(ratio) * (1 - 1e-12)


# --- per-R trial counts (more trials where the band holds fewer half-power widths) ---

def test_per_R_trial_counts_are_honoured_and_worker_independent():
    kw = dict(kinds=('point',), spacings=('wl',), bands=('third-octave',), seed=5)
    mg, Rg, key = [0.5, 2.0], [10.0, 40.0], 'point|wl|third-octave'
    t1 = cal.generate_tables(mg, Rg, trials=2, trials_by_R=[2, 5], workers=1, **kw)
    t2 = cal.generate_tables(mg, Rg, trials=2, trials_by_R=[2, 5], workers=2, **kw)
    assert t1['tables'] == t2['tables']
    assert t1['trials'] == 2 and t1['trials_by_R'] == [2, 5]
    two = cal.generate_tables(mg, Rg, trials=2, **kw)
    five = cal.generate_tables(mg, Rg, trials=5, **kw)
    assert 'trials_by_R' not in two                   # None keeps the uniform count
    tab, a, b = t1['tables'][key], two['tables'][key], five['tables'][key]
    for name in ('r', 's', 'w'):                      # column R = 10 drew 2 trials, R = 40 drew 5
        for q in range(3):
            for i in range(len(mg)):
                np.testing.assert_equal(tab[name][q][i][0], a[name][q][i][0])
                np.testing.assert_equal(tab[name][q][i][1], b[name][q][i][1])
    assert [row[1] for row in tab['r'][1]] != [row[1] for row in a['r'][1]]
    for bad in ([2], [2, 0]):
        with pytest.raises(ValueError, match='trials_by_R'):
            cal.generate_tables(mg, Rg, trials=2, trials_by_R=bad, **kw)


def test_per_R_trial_counts_round_trip_through_the_module(tmp_path, monkeypatch):
    t = _fake(_r)
    t['trials'], t['trials_by_R'] = 4, [40, 12, 4]
    path = tmp_path / '_tables_per_R.py'
    cal.write_module(t, str(path))
    spec = importlib.util.spec_from_file_location('_tables_per_R', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.TRIALS_BY_R == [40, 12, 4] and mod.TRIALS == 4
    assert 'trials per cell, by R: 40, 12, 4' in mod.__doc__
    monkeypatch.setitem(sys.modules, 'pydvma._overlap_tables', mod)
    assert cal.load_tables()['trials_by_R'] == [40, 12, 4]


# --- the shipped tables ---

def test_shipped_tables_load_and_match_estimator():
    t = cal.load_tables()
    assert t['version'] == ESTIMATOR_VERSION
    assert t['m_grid'][0] <= 0.1 and t['m_grid'][-1] >= 30
    assert t['R_grid'][0] <= 5 and t['R_grid'][-1] >= 1000
    assert len(t['tables']) == 12

def test_shipped_median_r_is_monotone_in_m():
    # between adjacent m rows of simulated cells the median r may rise by no more than
    # half the larger of the two cells' 16-84 % half-widths: Monte Carlo noise on a flat
    # curve, well inside the spread invert_m reports (it takes a running minimum anyway)
    t = cal.load_tables()
    filled = {tuple(c) for c in t['filled']}
    mg, Rg = t['m_grid'], t['R_grid']
    bad = []
    for key, tab in t['tables'].items():
        q16, med, q84 = (np.array(q, dtype=float) for q in tab['r'])
        hw = (q84 - q16) / 2
        for i in range(med.shape[0] - 1):
            for j in range(med.shape[1]):
                if (i, j) in filled or (i + 1, j) in filled:
                    continue
                # sub-one-mode bands (m*R < 1) are conditional on modes being present; picket fences make r rise there
                if mg[i] * Rg[j] < 1 or mg[i + 1] * Rg[j] < 1:
                    continue
                rise = med[i + 1, j] - med[i, j]
                if not rise <= 0.5 * max(hw[i, j], hw[i + 1, j]):
                    bad.append((key, i, j, rise, max(hw[i, j], hw[i + 1, j])))
    assert not bad, bad


def test_regenerated_cell_matches_the_shipped_table():
    # what ESTIMATOR_VERSION guards: a change to band_statistics or synthetic_frf that
    # moves the statistics leaves the shipped tables describing another estimator. One
    # shipped cell (point, 'wl', third octaves, m = 1.15, R = 9.7), regenerated with
    # 100 trials and a seed the shipped run did not use, must put its median r and w
    # within half the shipped cell's 16-84 % half-width (measured 0.06 and 0.14)
    t = cal.load_tables()
    key, i, j = 'point|wl|third-octave', 6, 1
    new = cal.generate_tables([t['m_grid'][i]], [t['R_grid'][j]], kinds=('point',),
                              spacings=('wl',), bands=('third-octave',), trials=100,
                              seed=20261205)['tables'][key]
    for name in ('r', 'w'):
        q16, q50, q84 = (np.array(q, dtype=float)[i, j] for q in t['tables'][key][name])
        assert abs(new[name][1][0][0] - q50) <= 0.5 * (q84 - q16) / 2, (name, new[name][1][0][0],
                                                                        q50, (q84 - q16) / 2)


def test_make_tables_full_defaults_match_the_shipped_tables():
    # a rebuild with --full and no --trials writes the shipped grid at the shipped count
    spec = importlib.util.spec_from_file_location(
        '_make_tables', Path(__file__).resolve().parents[1] / 'dev' / 'overlap' / 'make_tables.py')
    mt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mt)
    t, full = cal.load_tables(), mt.GRIDS['full']
    assert full['trials'] == t['trials'] == 380
    np.testing.assert_allclose(full['m'], t['m_grid'], rtol=1e-12)
    np.testing.assert_allclose(full['R'], t['R_grid'], rtol=1e-12)
