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
    assert np.mean(s_wl < 0.1) < 0.02      # GOE: P(s<0.1) ~ 0.8 %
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
