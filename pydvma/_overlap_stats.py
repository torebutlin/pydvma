"""Statistics for modal overlap, damping and mode density from measured FRFs.

Experimental: under validation; the API may change.

This module holds the building blocks: conversion to mobility, the
sliding direct-field (locally averaged) response of Woodhouse & Langley
(2012), Acta Acustica united with Acustica 98, 611, Eq. 7, and detection
of whether an FRF is a point FRF.

Units: f in Hz, omega = 2*pi*f. Mobility is (m/s)/N.
"""
import numpy as np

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
