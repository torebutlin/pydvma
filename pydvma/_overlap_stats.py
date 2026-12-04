"""Statistics for modal overlap, damping and mode density from measured FRFs.

Experimental: under validation; the API may change.

This module holds the building blocks: conversion to mobility, the
sliding direct-field (locally averaged) response of Woodhouse & Langley
(2012), Acta Acustica united with Acustica 98, 611, Eq. 7, and detection
of whether an FRF is a point FRF.

It also holds the per-band statistics (``band_statistics``) that the
estimator and the calibration-table generator share, so a table always
describes the estimator that reads it:

- the fluctuation variance ``r`` (Woodhouse & Langley 2012, Eqs 17-19)
  and the Re+Im statistic ``s`` (their Eqs 10 and 16);
- the correlation width ``w``: the half-width of a Lorentzian fitted to
  the frequency autocorrelation of ``|Y|^2`` (Schroeder 1962, J. Acoust.
  Soc. Am. 34, 1819), about ``eta*f`` for isolated and for overlapping
  modes;
- a count of prominent maxima of ``|Y|``;
- the band's signal to noise against a known noise floor (``band_snr``).

Units: f in Hz, omega = 2*pi*f. Mobility is (m/s)/N.
"""
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares
from scipy.signal import find_peaks

ESTIMATOR_VERSION = '1'
_POINT_FRACTION = 0.9      # fraction of Re Y > 0 that calls a point FRF
_TYPES = ('acc', 'vel', 'dsp')


def to_mobility(f, H, measurement_type):
    """Convert an FRF to mobility.

    Returns the mobility array, ``H/(iw)`` for 'acc', ``H`` for 'vel' and
    ``iw H`` for 'dsp'. The 0 Hz bin of an 'acc' FRF is NaN.

    Args:
        f: frequency axis in Hz.
        H: complex FRF values on ``f``.
        measurement_type: 'acc', 'vel' or 'dsp', what ``H`` measures.

    Raises:
        ValueError: ``measurement_type`` is not one of the three.
    """
    if measurement_type not in _TYPES:
        raise ValueError(f"measurement_type must be one of {_TYPES}, got {measurement_type!r}")
    H = np.asarray(H, dtype=complex)
    if measurement_type == 'vel':
        return H.copy()
    iw = 1j * 2 * np.pi * np.asarray(f, dtype=float)
    if measurement_type == 'dsp':
        return iw * H
    with np.errstate(divide='ignore', invalid='ignore'):
        Y = H / iw
    Y[np.asarray(f) == 0] = np.nan
    return Y


def _window_sums(cum, lo, hi):
    return cum[hi] - cum[lo]


def sliding_hann_mean(f, y, ratio, i0, i1):
    """Hann-weighted mean of ``y`` over a window of constant frequency ratio.

    The window for row ``i`` is ``[f/sqrt(ratio), f*sqrt(ratio)]`` with a
    Hann weight in ``ln f``. Runs in linear time with local cumulative sums.
    Non-finite ``y`` is ignored. Rows with ``f <= 0`` give NaN.

    Returns an array for rows ``i0:i1``. Rows outside ``i0:i1`` are used
    where the window reaches them, and the window is truncated at the data
    ends.

    Args:
        f: increasing frequency axis in Hz.
        y: real or complex values on ``f``.
        ratio: ratio of the window's upper to lower edge, above 1.
        i0: first row to evaluate.
        i1: one past the last row to evaluate.
    """
    f = np.asarray(f, dtype=float)
    y = np.asarray(y)
    n_out = max(i1 - i0, 0)
    out_dtype = complex if np.iscomplexobj(y) else float
    out = np.full(n_out, np.nan, dtype=out_dtype)
    if n_out == 0:
        return out
    half = np.sqrt(ratio)
    W = np.log(ratio)
    pos0 = int(np.searchsorted(f, 0.0, side='right'))      # first f > 0
    a = max(int(np.searchsorted(f, f[i0] / half, side='left')), pos0) if f[i0] > 0 else pos0
    b = int(np.searchsorted(f, f[i1 - 1] * half, side='right'))
    if b <= a:
        return out
    fs = f[a:b]
    u = np.log(fs)
    u0 = u[0]
    u = u - u0
    ys = y[a:b]
    good = np.isfinite(ys)
    ys = np.where(good, ys, 0)
    ph = np.exp(2j * np.pi * u / W)
    zero = np.zeros(1)
    c0 = np.concatenate([zero, np.cumsum(good.astype(float))])
    cph = np.concatenate([zero.astype(complex), np.cumsum(good * ph)])
    parts = [ys.real, ys.imag] if out_dtype is complex else [ys]
    cum0 = [np.concatenate([zero, np.cumsum(p)]) for p in parts]
    cum1 = [np.concatenate([zero.astype(complex), np.cumsum(p * ph)]) for p in parts]

    rows = np.arange(i0, i1)
    fr = f[rows]
    valid = fr > 0
    fq = np.where(valid, fr, 1.0)
    lo = np.searchsorted(fs, fq / half, side='left')
    hi = np.searchsorted(fs, fq * half, side='right')
    ur = np.log(fq) - u0
    rot = np.exp(-2j * np.pi * ur / W)
    den = 0.5 * _window_sums(c0, lo, hi) + 0.5 * (rot * _window_sums(cph, lo, hi)).real
    nums = []
    for c0_, c1_ in zip(cum0, cum1):
        nums.append(0.5 * _window_sums(c0_, lo, hi) + 0.5 * (rot * _window_sums(c1_, lo, hi)).real)
    with np.errstate(divide='ignore', invalid='ignore'):
        if out_dtype is complex:
            res = (nums[0] + 1j * nums[1]) / den
        else:
            res = nums[0] / den
    res = np.where(valid & (den > 0), res, np.nan)
    return res.astype(out_dtype)


def detect_kind(Y):
    """Classify a mobility as a point FRF, a reversed one, or a transfer FRF.

    A point mobility has a positive real part (conductance) everywhere.
    Returns ``(kind, fraction)`` with ``kind`` one of 'point',
    'point-reversed' or 'transfer' and ``fraction`` the share of finite
    bins with ``Re Y > 0``.

    Args:
        Y: complex mobility values.
    """
    Y = np.asarray(Y)
    Y = Y[np.isfinite(Y)]
    if Y.size == 0:
        return 'transfer', float('nan')
    frac = float(np.mean(Y.real > 0))
    if frac >= _POINT_FRACTION:
        return 'point', frac
    if frac <= 1.0 - _POINT_FRACTION:
        return 'point-reversed', frac
    return 'transfer', frac


def suggest_measurement_type(H):
    """Guess what a point FRF measures from the signs of its parts.

    A velocity FRF has a one-signed real part (either sign) on at least 0.9
    of the finite bins. Otherwise an acceleration FRF has ``Im H > 0`` and a
    displacement FRF ``Im H < 0`` on at least 0.9. Im H < 0 cannot tell
    displacement from a polarity-reversed acceleration.

    Returns 'vel', 'acc', 'dsp', or None when no rule holds.

    Args:
        H: complex FRF values.
    """
    H = np.asarray(H)
    H = H[np.isfinite(H)]
    if H.size == 0:
        return None
    if np.mean(H.real > 0) >= _POINT_FRACTION or np.mean(H.real < 0) >= _POINT_FRACTION:
        return 'vel'
    if np.mean(H.imag > 0) >= _POINT_FRACTION:
        return 'acc'
    if np.mean(H.imag < 0) >= _POINT_FRACTION:
        return 'dsp'
    return None


PEAK_PROMINENCE = 0.03
"""Prominence a maximum of ``|Y|`` needs to count as a peak, as a fraction of
the local rms ``sqrt(P)`` at the maximum (-30 dB).

A mode with modal constant ``A`` peaks at about ``A*sqrt(2/(3*pi*m))*sqrt(P)``
at low overlap ``m`` (Gaussian shapes), so the weak modes of a Gaussian
ensemble sit far below the local rms. In noise-free synthetic FRFs at
m = 0.12, 7.5 % of all maxima have a prominence under 0.03, 5.6 % under
0.02 and 10.6 % under 0.05; lowering the threshold towards zero finds at
most about one more peak per band. The cost of a low threshold is noise:
on its own it passes the maxima of a white noise floor in the troughs (at
m = 0.12, a floor 40 dB below the band's mean ``|Y|^2`` gives about 2.5
times too many peaks). ``PEAK_MIN_WIDTH_FRACTION`` drops those narrow
maxima, which keeps the count near its noise-free value down to 30 dB; a
weak mode whose prominence is near the noise level can then be lost.
"""
# Minimum width of a counted peak at half its prominence, as a fraction of
# the measured correlation width in bins (hw_bins). An isolated |Y| peak is
# about sqrt(3)*w wide at half prominence, so half the measured w keeps every
# real peak (the measured w is itself biased low) and drops the 1-2-bin
# maxima of a noise floor. One bin when hw_bins is not finite.
PEAK_MIN_WIDTH_FRACTION = 0.5
_RHO_HALF = 0.5          # rho level that defines the starting width w0
_MIN_LAGS = 10           # fewest lags fitted
_LAGS_PER_W0 = 10        # lags fitted per starting width, before the cap
_MAX_LAG_FRACTION = 4    # at most n_bins // 4 lags
# A fitted amplitude must exceed this many standard deviations of the
# autocorrelation of white noise (1/sqrt(n_bins) at any lag) to count as a
# correlation; a band of noise alone then gives no width.
_RHO_AMP_SIGMAS = 3.0
_MIN_FIT_AMP = 1e-6      # numerically zero amplitude, the floor in any case
_MIN_W_LAGS = 0.5        # below half the first lag, a and w are not separable


@dataclass
class BandStats:
    """Statistics of one frequency band of a mobility.

    Every statistic uses the band's rows after the bins where ``Y``, ``D``
    or ``P`` is not finite, or ``P`` is zero, are dropped. ``peaks``
    indexes those kept rows, not the full frequency axis.

    Attributes:
        n_bins: number of kept rows.
        r: fluctuation variance. Point: ``mean((Re Y - Re D)^2) / mean(Re D)^2``. Transfer: ``mean((|Y|^2 - P)^2) / mean(P)^2``.
        s: Re+Im statistic, point only: ``mean(|Y - D|^2) / mean(Re D)^2``. NaN for a transfer FRF.
        w_hz: correlation width in Hz, the half-width of the Lorentzian fitted to ``rho``.
        hw_bins: ``w_hz`` in frequency bins.
        lags_hz: the fitted lags in Hz, ``1..L`` bins.
        rho: the normalised autocorrelation of ``|Y|^2/P - 1`` at ``lags_hz``.
        rho_fit: the fitted Lorentzian ``a / (1 + (lag/w)^2)`` at ``lags_hz``.
        Y_dir: the band mean of the sliding direct field ``D``.
        y2_mean: the band mean of the sliding mean ``P`` of ``|Y|^2``.
        peaks: indices into the kept band rows of the counted maxima of ``|Y|``.
        rho_amp: the fitted amplitude ``a``; NaN when the fit is rejected.
    """
    n_bins: int
    r: float
    s: float
    w_hz: float
    hw_bins: float
    lags_hz: np.ndarray = field(repr=False)
    rho: np.ndarray = field(repr=False)
    rho_fit: np.ndarray = field(repr=False)
    Y_dir: complex
    y2_mean: float
    peaks: np.ndarray = field(repr=False)
    rho_amp: float = float('nan')


def _autocorrelation(x):
    """Biased normalised autocorrelation of ``x`` at lags ``0..len(x)-1``, by FFT."""
    N = x.size
    nfft = 1 << int(np.ceil(np.log2(max(2 * N - 1, 1))))
    X = np.fft.rfft(x, nfft)
    c = np.fft.irfft(X.real**2 + X.imag**2, nfft)[:N] / N
    if not c[0] > 0:
        return np.full(N, np.nan)
    return c / c[0]


def _lorentzian(lags, a, w):
    """The fitted correlation shape ``a / (1 + (lag/w)^2)``."""
    return a / (1.0 + (lags / w) ** 2)


def _fit_width(lags_hz, rho, w0, min_amp=_MIN_FIT_AMP):
    """Fit ``a / (1 + (lag/w)^2)`` to ``rho`` with a free amplitude.

    Returns ``(w, a)``, or ``(nan, nan)`` when there is nothing to fit or the
    fit is rejected: the solver fails, ``a <= min_amp`` (no correlation, or
    an anti-correlation), ``w`` lies beyond the last fitted lag (the
    correlation does not decay inside the lags), or ``w`` is below half the
    first lag (``rho ~ a*w^2/lag^2`` there, so ``a`` and ``w`` are not
    separable).
    """
    nan = float('nan')
    good = np.isfinite(rho) & np.isfinite(lags_hz)
    lags_hz, rho = lags_hz[good], rho[good]
    if lags_hz.size < 2 or not (np.isfinite(w0) and w0 > 0):
        return nan, nan
    a0 = 1.0

    def res(p):
        return _lorentzian(lags_hz, p[0], np.exp(p[1])) - rho

    def jac(p):
        w = np.exp(p[1])
        q = 1.0 / (1.0 + (lags_hz / w) ** 2)
        # d/d(ln w) of a*q = a * q^2 * 2 (lag/w)^2
        return np.column_stack([q, 2.0 * p[0] * q * q * (lags_hz / w) ** 2])

    sol = least_squares(res, [a0, np.log(w0)], jac=jac, method='lm')
    a, w = float(sol.x[0]), float(np.exp(sol.x[1]))
    if (not sol.success or not (np.isfinite(a) and np.isfinite(w))
            or a <= min_amp or w > lags_hz[-1] or w < _MIN_W_LAGS * lags_hz[0]):
        return nan, nan
    return w, a


def _band_fields(f, Y, i0, i1, ratio):
    """The sliding means ``D`` of ``Y`` and ``P`` of ``|Y|^2`` over rows ``i0:i1``, and
    the mask of the rows every band statistic keeps: ``Y``, ``D`` and ``P`` finite,
    ``P > 0``."""
    D = sliding_hann_mean(f, Y, ratio, i0, i1)
    P = sliding_hann_mean(f, np.abs(Y) ** 2, ratio, i0, i1)
    keep = np.isfinite(Y[i0:i1]) & np.isfinite(D) & np.isfinite(P) & (P > 0)
    return D, P, keep


def band_snr(f: np.ndarray, Y: np.ndarray, noise_Y2: np.ndarray | None, i0: int, i1: int,
             ratio: float) -> tuple[int, float]:
    """Signal to noise of one band of a mobility, on the rows ``band_statistics`` keeps.

    The noise floor goes through the same sliding Hann mean as ``|Y|^2``
    (``sliding_hann_mean``, window ``ratio``), so a spike just outside the
    band, which both windows reach, weighs on both alike. The band means of
    the two are taken over the kept rows where the noise's sliding mean is
    finite.

    Returns ``(n_bins, snr_db)``: the number of kept rows (``BandStats.n_bins``)
    and ``10*log10`` of the band mean of ``P`` over the band mean of the
    noise's sliding mean. ``snr_db`` is NaN when ``noise_Y2`` is None or no
    row has both.

    Args:
        f: uniform frequency axis in Hz.
        Y: complex mobility on ``f``.
        noise_Y2: the noise floor of ``|Y|^2`` on ``f``, or None.
        i0: first row of the band.
        i1: one past the last row of the band.
        ratio: ratio of the band's upper to lower edge, the sliding window.
    """
    f = np.asarray(f, dtype=float)
    Y = np.asarray(Y, dtype=complex)
    i0, i1 = int(i0), int(i1)
    _, P, keep = _band_fields(f, Y, i0, i1, ratio)
    n = int(np.count_nonzero(keep))
    if noise_Y2 is None or n == 0:
        return n, float('nan')
    Pn = sliding_hann_mean(f, np.asarray(noise_Y2, dtype=float), ratio, i0, i1)
    rows = keep & np.isfinite(Pn)
    if not rows.any():
        return n, float('nan')
    with np.errstate(divide='ignore', over='ignore', invalid='ignore'):
        return n, float(10 * np.log10(np.mean(P[rows]) / np.mean(Pn[rows])))


def band_statistics(f: np.ndarray, Y: np.ndarray, i0: int, i1: int, ratio: float,
                    kind: str, noise_Y2: np.ndarray | None = None) -> BandStats:
    """Statistics of a mobility over one band of rows.

    The direct field ``D`` and the local power ``P`` are the sliding
    Hann-weighted means (``sliding_hann_mean``) of ``Y`` and ``|Y|^2``
    over a window of the band's own frequency ``ratio``. Bins where ``Y``,
    ``D`` or ``P`` is not finite, or ``P`` is zero, are dropped from every
    statistic.

    The correlation width comes from ``x = |Y|^2/P - 1``; ``P`` is its only
    detrend (no further mean is removed). ``x`` is placed on the band's
    uniform grid with dropped bins as zero, so lags stay in Hz. Its biased
    autocorrelation (by FFT), normalised at lag 0, is fitted over lags
    ``1..L`` bins (never lag 0, where noise piles up) by
    ``a / (1 + (lag/w)^2)`` with a free amplitude ``a``, by
    ``scipy.optimize.least_squares`` starting at ``w0``, the first lag
    where the autocorrelation falls below 0.5, and
    ``L = min(n_bins // 4, max(10, 10*w0/df))``. The raw ``w`` is biased
    low when the band holds few correlation widths; the calibration tables
    carry that bias.

    ``w_hz`` (and ``hw_bins``, ``rho_amp``, ``rho_fit``) is NaN when the fit
    is rejected: the solver fails; ``a`` is not above ``3/sqrt(n_bins)``,
    three standard deviations of the autocorrelation of white noise, so a
    band of noise without modes gives no width; ``w`` lies beyond the last
    fitted lag (the correlation does not decay within the band); or ``w`` is
    below half a bin, where ``a`` and ``w`` cannot be told apart. The peaks
    then use the one-bin minimum width.

    Peaks are the maxima of ``|Y|`` (``scipy.signal.find_peaks``) whose
    prominence exceeds ``PEAK_PROMINENCE * sqrt(P)`` and whose width at half
    prominence is at least ``max(1, PEAK_MIN_WIDTH_FRACTION * hw_bins)``
    bins (1 bin when ``hw_bins`` is not finite). With a known noise floor
    ``noise_Y2`` the prominence must also exceed ``3*sqrt(noise_Y2)``, three
    times the noise's rms ``|Y|`` (a non-finite ``noise_Y2`` bin adds
    nothing).

    Returns a ``BandStats``.

    Args:
        f: uniform frequency axis in Hz.
        Y: complex mobility on ``f``.
        i0: first row of the band.
        i1: one past the last row of the band.
        ratio: ratio of the band's upper to lower edge, the sliding window.
        kind: 'point' or 'transfer'.
        noise_Y2: the noise floor of ``|Y|^2`` on ``f``, or None when it is not known.

    Raises:
        ValueError: ``kind`` is not 'point' or 'transfer'.
    """
    if kind not in ('point', 'transfer'):
        raise ValueError(f"kind must be 'point' or 'transfer', got {kind!r}")
    f = np.asarray(f, dtype=float)
    Y = np.asarray(Y, dtype=complex)
    i0, i1 = int(i0), int(i1)
    nan = float('nan')
    df = (f[i1 - 1] - f[i0]) / (i1 - 1 - i0) if i1 - i0 >= 2 else nan
    D, P, keep = _band_fields(f, Y, i0, i1, ratio)
    Yb = Y[i0:i1]
    pos = np.flatnonzero(keep)
    Yb, D, P = Yb[keep], D[keep], P[keep]
    n = int(pos.size)
    empty = np.zeros(0)
    if n == 0:
        return BandStats(0, nan, nan, nan, nan, empty, empty, empty,
                         complex(nan, nan), nan, np.zeros(0, dtype=int), nan)
    y2 = Yb.real ** 2 + Yb.imag ** 2
    y2_mean = float(np.mean(P))
    Y_dir = complex(np.mean(D))
    with np.errstate(divide='ignore', invalid='ignore'):
        if kind == 'point':
            den = np.mean(D.real) ** 2
            r = float(np.mean((Yb.real - D.real) ** 2) / den)
            s = float(np.mean(np.abs(Yb - D) ** 2) / den)
        else:
            r = float(np.mean((y2 - P) ** 2) / y2_mean ** 2)
            s = nan

    # correlation width
    x = y2 / P - 1.0
    grid = np.zeros(pos[-1] - pos[0] + 1)
    grid[pos - pos[0]] = x
    rho_all = _autocorrelation(grid)
    L_cap = n // _MAX_LAG_FRACTION
    below = np.flatnonzero(rho_all[1:] < _RHO_HALF)
    k0 = int(below[0]) + 1 if below.size else L_cap
    L = int(min(L_cap, max(_MIN_LAGS, _LAGS_PER_W0 * k0)))
    L = min(L, rho_all.size - 1)
    if L >= 1 and np.isfinite(df):
        k = np.arange(1, L + 1)
        lags_hz = k * df
        rho = rho_all[1:L + 1]
        min_amp = max(_MIN_FIT_AMP, _RHO_AMP_SIGMAS / np.sqrt(n))
        w_hz, a = _fit_width(lags_hz, rho, k0 * df, min_amp)
        rho_fit = _lorentzian(lags_hz, a, w_hz) if np.isfinite(w_hz) else np.full(L, nan)
    else:
        lags_hz = rho = rho_fit = empty
        w_hz = a = nan
    hw_bins = w_hz / df

    min_width = max(1.0, PEAK_MIN_WIDTH_FRACTION * hw_bins) if np.isfinite(hw_bins) else 1.0
    prominence = PEAK_PROMINENCE * np.sqrt(P)
    if noise_Y2 is not None:
        floor = np.asarray(noise_Y2, dtype=float)[i0:i1][keep]
        prominence = np.fmax(prominence, 3.0 * np.sqrt(floor))
    peaks, _ = find_peaks(np.abs(Yb), prominence=prominence, width=min_width, rel_height=0.5)
    return BandStats(n, r, s, float(w_hz), float(hw_bins), lags_hz, rho, rho_fit,
                     Y_dir, y2_mean, peaks, float(a))
