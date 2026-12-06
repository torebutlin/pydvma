"""Synthetic mobility FRFs for validating the modal overlap estimators.

Experimental: under validation; the API may change.

A structure is a sum of lightly damped modes with a chosen spacing
statistic, modal constants and loss factor. The point-mobility mean
conductance follows Woodhouse & Langley (2012), Acta Acustica united with
Acustica 98, 611, Eq. 10, written in Hz: ``Re<Y> = n / (4 M)`` for mode
density ``n`` (modes per Hz) and mass ``M``.

Spacings:

- ``'wl'``: eigenvalues of a Gaussian orthogonal ensemble, the "irregular
  structure" spacing of that paper (level repulsion, Wigner surmise);
- ``'random'``: independent uniform frequencies (Poisson spacings);
- ``'even'``: a picket fence with a small uniform jitter.

Units: f in Hz, omega = 2*pi*f, eta = 2*zeta, n modes per Hz.
"""
import numpy as np
from scipy.linalg import eigvalsh_tridiagonal

SPACINGS = ('wl', 'random', 'even')
SHAPES = ('gaussian', 'sin')
EVEN_JITTER = 0.1      # picket-fence jitter, fraction of the mean spacing
_GOE_BLOCK = 2000      # matrix size per stitched block
_MODE_CHUNK = 200      # modes summed at once when evaluating the FRF


def _goe_block(rng):
    """Unfolded central half of one GOE spectrum, unit mean spacing, from 0."""
    N = _GOE_BLOCK
    diag = rng.normal(0.0, np.sqrt(2.0), N)
    off = np.sqrt(rng.chisquare(np.arange(N - 1, 0, -1)))   # beta = 1
    ev = eigvalsh_tridiagonal(diag, off) / np.sqrt(2.0)
    R = np.sqrt(2.0 * N)
    x = np.clip(ev / R, -1.0, 1.0)
    cdf = 0.5 + (x * np.sqrt(1.0 - x**2) + np.arcsin(x)) / np.pi
    u = N * cdf
    u = u[(cdf >= 0.25) & (cdf <= 0.75)]
    return u - u[0]


def natural_frequencies(n, f_lo, f_hi, spacing, rng):
    """Draw natural frequencies with mean density ``n`` per Hz.

    Returns the sorted frequencies in Hz inside ``[f_lo, f_hi]``.

    Args:
        n: mean modal density in modes per Hz.
        f_lo: lower edge of the range in Hz.
        f_hi: upper edge of the range in Hz.
        spacing: one of ``SPACINGS``.
        rng: a ``numpy.random.Generator``.
    """
    if spacing not in SPACINGS:
        raise ValueError(f"spacing must be one of {SPACINGS}, got {spacing!r}")
    span = f_hi - f_lo
    count = int(round(n * span))
    if spacing == 'random':
        return np.sort(rng.uniform(f_lo, f_hi, count))
    if spacing == 'even':
        k = np.arange(count) + 0.5
        k = k + rng.uniform(-EVEN_JITTER, EVEN_JITTER, count)
        return np.sort(np.clip(f_lo + k / n, f_lo, f_hi))
    # 'wl': stitch independent unit-spacing GOE blocks until the range is covered
    pos, start = [], -rng.uniform(0.0, 1.0)
    while start < n * span:
        u = _goe_block(rng)
        pos.append(start + u)
        start += u[-1] + 1.0
    u = np.concatenate(pos)
    fn = f_lo + u / n
    return fn[(fn >= f_lo) & (fn <= f_hi)]


def _shape_factor(count, shapes, rng):
    if shapes == 'gaussian':
        return rng.standard_normal(count)
    if shapes == 'sin':
        theta = rng.uniform(0.0, 2 * np.pi, count)
        psi = rng.uniform(0.0, 2 * np.pi, count)
        return 2.0 * np.sin(theta) * np.sin(psi)
    raise ValueError(f"shapes must be one of {SHAPES}, got {shapes!r}")


def modal_constants(count, kind, shapes, rng):
    """Draw real modal constants (mass-normalised residues).

    Returns an array of ``count`` constants. Point constants are
    non-negative with mean 1 in expectation; transfer constants have either
    sign.

    Args:
        count: number of modes.
        kind: ``'point'`` gives u squared; ``'transfer'`` gives u times v.
        shapes: one of ``SHAPES``, the distribution of the mode shape u.
        rng: a ``numpy.random.Generator``.
    """
    if kind not in ('point', 'transfer'):
        raise ValueError(f"kind must be 'point' or 'transfer', got {kind!r}")
    u = _shape_factor(count, shapes, rng)
    if kind == 'point':
        return u * u
    return u * _shape_factor(count, shapes, rng)


def synthetic_frf(n, eta, f_range, df, *, spacing='wl', shapes='gaussian',
                  kind='point', mass=1.0, margin=0.25, rng=None):
    """Build a synthetic mobility FRF.

    Returns the frequency axis in Hz, ``arange(f_lo, f_hi, df)``, followed
    by the complex mobility on that axis in (m/s)/N, as two arrays.

    Args:
        n (float): mean modal density in modes per Hz.
        eta (float): loss factor (2 zeta), common to every mode.
        f_range (tuple): ``(f_lo, f_hi)`` in Hz of the returned axis.
        df (float): frequency step in Hz.
        spacing (str): one of ``SPACINGS``.
        shapes (str): one of ``SHAPES``.
        kind (str): ``'point'`` or ``'transfer'``.
        mass (float): total mass, in kg.
        margin (float): fraction of the range added each side for out-of-band modes.
        rng (numpy.random.Generator or None): a ``numpy.random.Generator``, or None for a fresh one.
    """
    rng = np.random.default_rng() if rng is None else rng
    f_lo, f_hi = f_range
    f = np.arange(f_lo, f_hi, df)
    fn = natural_frequencies(n, f_lo * (1 - margin), f_hi * (1 + margin),
                             spacing, rng)
    A = modal_constants(len(fn), kind, shapes, rng) / mass
    w = 2 * np.pi * f
    wn = 2 * np.pi * fn
    Y = np.zeros(len(f), dtype=complex)
    for i in range(0, len(fn), _MODE_CHUNK):
        wc = wn[i:i + _MODE_CHUNK][:, None]
        Ac = A[i:i + _MODE_CHUNK][:, None]
        Y += np.sum(Ac * 1j * w / (wc**2 - w**2 + 1j * eta * wc * w), axis=0)
    return f, Y
