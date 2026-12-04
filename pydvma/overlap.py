"""Loss factor, modal overlap and modal density, band by band, from a measured FRF.

Experimental: under validation; the API may change.

``estimate_overlap`` converts a transfer function to mobility ``Y`` and
works through IEC octave or third-octave bands. In each band it estimates
the loss factor ``eta``, the modal overlap ``m = n*eta*f`` and the modal
density ``n`` (modes per Hz), each with an interval. The routes:

1. Correlation width: ``eta`` from the half-width of the frequency
   autocorrelation of ``|Y|^2`` (Schroeder 1962), corrected for its
   finite-band bias by simulated calibration tables.
2. Fluctuation variance: ``m`` from the relative variance of ``Re Y`` (point
   FRF) or of ``|Y|^2`` (transfer FRF), read off the calibration tables
   (Woodhouse & Langley 2012, Eqs 17-19).
3. Re+Im: ``m`` from the fluctuation of ``Re Y`` and ``Im Y`` together, a
   consistency check for a point FRF (Woodhouse & Langley 2012, Eqs 10,
   16 and 20).
4. Peak count: ``n`` from the prominent maxima of ``|Y|`` where the peaks are
   separate; maxima merge at high overlap (Schroeder & Kuttruff 1962).
5. Band decay: ``eta`` from the decay of the impulse response in each band,
   on request.

Each band is given one of the ``REGIMES``, which says which route its
headline values come from:

- ``'statistical'``: enough modes overlap for the variance route; ``m`` from
  route 2 and ``n = m/(eta*f)``.
- ``'separate'``: the peaks are separate, or too few modes are expected for
  the variance route; ``n`` from the peak count and ``m = n*eta*f``.
- ``'under-resolved'``: the correlation half-width is under
  ``UNDER_RESOLVED_BINS`` bins; ``eta`` is uncorrected and ``n`` comes from
  the peak count.
- ``'empty'``: too few bins, no measurable correlation width, or too few
  peaks; no headline values.
- ``'noise'``: the band is at the noise floor; no headline values.

The statistical background is that of statistical energy analysis (Lyon
1969) and of the ensemble statistics of random systems (Langley & Brown
2004).

Units: f in Hz, omega = 2*pi*f, eta = 2*zeta, n in modes per Hz,
m = n*eta*f. Mobility is (m/s)/N when the FRF is calibrated.

References:

- J. Woodhouse and R. S. Langley (2012). Interpreting the input admittance
  of violins and guitars. Acta Acustica united with Acustica 98, 611-628.
- M. R. Schroeder (1962). Frequency-correlation functions of frequency
  responses in rooms. J. Acoust. Soc. Am. 34, 1819-1823.
- M. R. Schroeder and K. H. Kuttruff (1962). On frequency response curves
  in rooms. J. Acoust. Soc. Am. 34, 76-80.
- R. H. Lyon (1969). Statistical analysis of power injection and response
  in structures and rooms. J. Acoust. Soc. Am. 45, 545-565.
- R. S. Langley and A. W. M. Brown (2004). The ensemble statistics of the
  energy of a random system subjected to harmonic excitation. J. Sound
  Vib. 275, 823-846.
"""
import math
from dataclasses import dataclass, field, fields, is_dataclass

import numpy as np
from scipy.optimize import brentq

from . import acoustics
from ._overlap_calib import BAND_RATIOS, _table, eta_bias, invert_m, load_tables
from ._overlap_sim import SPACINGS, synthetic_frf
from ._overlap_stats import (ESTIMATOR_VERSION, band_statistics, detect_kind,
                             suggest_measurement_type, to_mobility)

MIN_BAND_BINS = 32
"""Fewest finite bins a band needs; below it the band is 'empty'."""

UNDER_RESOLVED_BINS = 3.0
"""Fewest frequency bins per correlation half-width before a band is
'under-resolved'. Also sets the default lower frequency limit."""

NOISE_MARGIN_DB = 10.0
"""A band whose mean ``|Y|^2`` is within this many dB of the noise floor is
'noise'."""

COHERENCE_MIN = 0.8
"""A band whose median coherence is below this is 'noise'."""

POINT_FRACTION = 0.9
"""Fraction of bins with ``Re Y > 0`` that classes an FRF as a point FRF
(at most ``1 - POINT_FRACTION`` classes it as a point FRF of reversed
polarity)."""

SEPARATE_M = 0.5
"""Overlap below which the peaks are separate. Both the peak count's
``n_peaks*eta*f`` and, when it gives one, the variance route's ``m`` must
be below it: above ``m`` of about 1 the maxima of ``|Y|`` lie one or two
half-power widths apart whatever the overlap, so the peak count alone
levels off near 0.3-0.4."""

MIN_EXPECTED_MODES = 5
"""Fewest expected modes ``m*R`` in a band for the variance route."""

MIN_PEAKS = 2
"""Fewest counted peaks in a band without fitted modes; below it the band is
'empty'."""

MAX_ITER = 5
"""Not a limit on the corrected loss factor, which ``estimate_overlap``
finds as the root of its fixed-point equation with a bracketing solver.
Used only when no root can be bracketed: then at most this many passes of
the plain iteration ``eta -> R -> m -> eta`` give the value, noted as "did
not settle"."""

BOOTSTRAP_DRAWS = 500
"""Bootstrap draws for the intervals that resample modes or lines."""

T60_ETA = 3 * math.log(10) / math.pi
"""Loss factor from a reverberation time: ``eta = T60_ETA / (f*T60)``."""

REGIMES = ('statistical', 'separate', 'under-resolved', 'empty', 'noise')
"""Band regimes, in no particular order; see the module docstring."""

_TYPES = ('acc', 'vel', 'dsp')
_FRF_KINDS = ('auto', 'point', 'transfer')
_ETA0 = 0.001          # loss factor the default lower limit resolves (UNDER_RESOLVED_BINS bins)
_TOP_FRACTION = 0.45   # default upper limit, as a fraction of fs
_SETTLE = 0.01         # the fallback iteration stops when eta changes by less than this fraction
_XTOL = 1e-4           # root tolerance in ln(eta)
_WIDENINGS = 4         # times the root bracket is widened (by a factor 2 each side) before giving up

# Per-band LineResult fields that start as NaN; the others are set in _blank_line.
_NAN_FIELDS = ('hw_bins', 'eta', 'eta_lo', 'eta_hi', 'eta_decay',
               'm', 'm_lo', 'm_hi', 'm_var', 'm_var_lo', 'm_var_hi',
               'm_reim', 'm_reim_lo', 'm_reim_hi',
               'n', 'n_lo', 'n_hi', 'n_var', 'n_reim', 'n_peaks', 'peak_count',
               'n_fit', 'eta_fit', 'fit_count', 'M', 'M_lo', 'M_hi',
               'r', 's', 'snr_db')


@dataclass
class LineResult:
    """Band-by-band results for one FRF line.

    Every per-band attribute has one entry per band of the
    ``OverlapResult``. NaN (or '' or False) marks a value that was not
    computed. Intervals are the 16th to 84th percentiles of the calibration
    tables unless stated otherwise.

    Attributes:
        label: the line's name, ``test_name`` or ``'line <i>'``, with ``' ch<k>'`` for a multi-column TfData.
        kind: 'point' or 'transfer', the kind the statistics and tables use.
        kind_fraction: fraction of finite bins in the band range with ``Re Y > 0``, before any flip.
        polarity_flipped: True when the line read as a point FRF of reversed polarity and ``Y`` was negated.
        measurement_type: what the FRF measures, 'acc', 'vel' or 'dsp', as used.
        suggested_type: the measured-as type a point FRF's signs suggest, or None.
        regime: one of ``REGIMES`` per band.
        reason: why the band has its regime, or a note ('' when there is nothing to say).
        n_bins: bins used in the band's statistics.
        hw_bins: correlation half-width in bins.
        eta: loss factor, table-corrected (raw ``w/f_c`` when 'under-resolved').
        eta_lo: lower end of the loss factor's interval.
        eta_hi: upper end of the loss factor's interval.
        eta_decay: loss factor from the band decay (route 5).
        eta_decay_trusted: True where the band decay fit is trusted.
        m: headline modal overlap.
        m_lo: lower end of the overlap's interval.
        m_hi: upper end of the overlap's interval; inf when ``m`` is a lower bound.
        m_lower_bound: True where ``m`` is a lower bound.
        m_route: route of the headline overlap, 'variance' or 'peaks' ('' when none).
        m_var: overlap from the fluctuation variance (route 2).
        m_var_lo: lower end of ``m_var``'s interval.
        m_var_hi: upper end of ``m_var``'s interval.
        m_reim: overlap from the Re+Im statistic (route 3).
        m_reim_lo: lower end of ``m_reim``'s interval.
        m_reim_hi: upper end of ``m_reim``'s interval.
        n: headline modal density in modes per Hz.
        n_lo: lower end of the density's interval.
        n_hi: upper end of the density's interval.
        n_route: route of the headline density, 'variance' or 'peaks' ('' when none).
        n_var: density from the variance route, ``m_var/(eta*f_c)``.
        n_reim: density from the Re+Im route.
        n_peaks: density from the peak count, ``peak_count/(f_hi - f_lo)``.
        peak_count: counted peaks in the band.
        n_fit: density of fitted modes.
        eta_fit: mean loss factor of the fitted modes.
        fit_count: fitted modes in the band.
        M: mass in kg, from a calibrated point FRF.
        M_lo: lower end of the mass's interval.
        M_hi: upper end of the mass's interval.
        mass_reason: why there is no mass ('' when there is one, or before it is computed).
        Y_dir: band mean of the sliding direct field, complex.
        r: fluctuation variance statistic of ``band_statistics``.
        s: Re+Im statistic of ``band_statistics`` (point FRF only).
        snr_db: band mean ``|Y|^2`` over the noise floor, in dB.
        alpha_fit: mode-shape kurtosis suggested by the fitted modes.
        alpha_fit_lo: lower end of ``alpha_fit``'s interval.
        alpha_fit_hi: upper end of ``alpha_fit``'s interval.
        alpha_fit_modes: fitted modes behind ``alpha_fit``.
    """
    label: str
    kind: str
    kind_fraction: float
    polarity_flipped: bool
    measurement_type: str
    suggested_type: str | None
    regime: list
    reason: list
    n_bins: np.ndarray
    hw_bins: np.ndarray
    eta: np.ndarray
    eta_lo: np.ndarray
    eta_hi: np.ndarray
    eta_decay: np.ndarray
    eta_decay_trusted: np.ndarray
    m: np.ndarray
    m_lo: np.ndarray
    m_hi: np.ndarray
    m_lower_bound: np.ndarray
    m_route: list
    m_var: np.ndarray
    m_var_lo: np.ndarray
    m_var_hi: np.ndarray
    m_reim: np.ndarray
    m_reim_lo: np.ndarray
    m_reim_hi: np.ndarray
    n: np.ndarray
    n_lo: np.ndarray
    n_hi: np.ndarray
    n_route: list
    n_var: np.ndarray
    n_reim: np.ndarray
    n_peaks: np.ndarray
    peak_count: np.ndarray
    n_fit: np.ndarray
    eta_fit: np.ndarray
    fit_count: np.ndarray
    M: np.ndarray
    M_lo: np.ndarray
    M_hi: np.ndarray
    mass_reason: str
    Y_dir: np.ndarray
    r: np.ndarray
    s: np.ndarray
    snr_db: np.ndarray
    alpha_fit: float
    alpha_fit_lo: float
    alpha_fit_hi: float
    alpha_fit_modes: int


def _blank_line(n_bands, **identity):
    """A ``LineResult`` with every per-band value unset (NaN, '', False)."""
    nan = float('nan')
    return LineResult(
        **identity,
        **{name: np.full(n_bands, nan) for name in _NAN_FIELDS},
        regime=[''] * n_bands, reason=[''] * n_bands,
        n_bins=np.zeros(n_bands, dtype=int),
        eta_decay_trusted=np.zeros(n_bands, dtype=bool),
        m_lower_bound=np.zeros(n_bands, dtype=bool),
        m_route=[''] * n_bands, n_route=[''] * n_bands,
        mass_reason='', Y_dir=np.full(n_bands, complex(nan, nan)),
        alpha_fit=nan, alpha_fit_lo=nan, alpha_fit_hi=nan, alpha_fit_modes=0)


def _json(x):
    """``x`` as JSON-clean Python: NaN -> None, inf -> 'inf', complex -> [re, im]."""
    if is_dataclass(x) and not isinstance(x, type):
        return {f.name: _json(getattr(x, f.name)) for f in fields(x)
                if not f.name.startswith('_')}
    if isinstance(x, dict):
        return {str(k): _json(v) for k, v in x.items()}
    if isinstance(x, np.ndarray):
        return _json(x.tolist())
    if isinstance(x, (list, tuple)):
        return [_json(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (complex, np.complexfloating)):
        return [_json(float(x.real)), _json(float(x.imag))]
    if isinstance(x, (float, np.floating)):
        x = float(x)
        if math.isnan(x):
            return None
        if math.isinf(x):
            return 'inf' if x > 0 else '-inf'
        return x
    return x


@dataclass
class OverlapResult:
    """Results of ``estimate_overlap``: the bands and one ``LineResult`` per line.

    Attributes:
        fc: band centre frequencies in Hz (exact IEC midbands).
        f_lo: band lower edges in Hz.
        f_hi: band upper edges in Hz.
        bands: 'octave' or 'third-octave'.
        settings: the settings the estimate used, with the resolved ``f_range`` and the estimator version.
        lines: one ``LineResult`` per line, in input order.
        pooled: the pooled result over the lines, or None.
    """
    fc: np.ndarray
    f_lo: np.ndarray
    f_hi: np.ndarray
    bands: str
    settings: dict
    lines: list
    pooled: LineResult | None = None
    _inputs: dict | None = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict:
        """The result as JSON-clean nested dicts and lists.

        Returns a dict of the public attributes, with every array a list,
        every LineResult a dict, NaN as None, infinity as 'inf' (or '-inf')
        and a complex value as ``[re, im]``.
        """
        return _json(self)


def _line_specs(tf_data, channel):
    """``[(TfData, column, label)]`` for one TfData or a list of ``(TfData, channel)``."""
    if isinstance(tf_data, (list, tuple)):
        items = [it if isinstance(it, (list, tuple)) else (it, channel) for it in tf_data]
    else:
        items = [(tf_data, channel)]
    out = []
    for i, (tf, ch) in enumerate(items):
        label = getattr(tf, 'test_name', None) or f'line {i}'
        if np.ndim(tf.tf_data) == 2 and np.shape(tf.tf_data)[1] > 1:
            label += f' ch{int(ch)}'
        out.append((tf, int(ch), label))
    return out


def _axis_and_frf(tf, ch, label):
    """The frequency axis, its step and the calibrated FRF column of one line.

    Raises:
        ValueError: the axis has fewer than two bins or is not uniform.
    """
    f = np.asarray(tf.freq_axis, dtype=float).ravel()
    H = np.asarray(tf.tf_data)
    H = (H[:, ch] if H.ndim == 2 else H).astype(complex)
    cal = tf.channel_cal_factors
    if cal is not None:
        H = H * np.asarray(cal, dtype=float).ravel()[ch]
    df = (f[-1] - f[0]) / (f.size - 1) if f.size >= 2 else float('nan')
    if not df > 0 or np.ptp(np.diff(f)) > 1e-6 * df:
        raise ValueError(f"estimate_overlap needs a uniform frequency axis; {label!r} has "
                         f"{f.size} bins that are not evenly spaced (a BLA estimate keeps "
                         "only its excited bins)")
    return f, df, H


def _default_range(f, df, bands):
    """Default ``(f_lo, f_hi)``: the first bin resolving ``_ETA0`` to 0.45*fs, fs = 2*f[-1].

    When no whole band of the ``bands`` ladder fits in that range (the first
    bin lies above 0.45*fs, or too close below it), the range starts at the
    first positive bin instead, so the bands still exist and get regimes.
    """
    top = _TOP_FRACTION * 2.0 * f[-1]
    low = UNDER_RESOLVED_BINS * df / _ETA0
    if low < top:
        low = float(f[min(int(np.searchsorted(f, low, side='left')), f.size - 1)])
        if acoustics.band_table(bands, low, top)['centre']:
            return low, top
    pos = f[f > 0]
    return (float(pos[0]) if pos.size else top), top


def _informative(inv):
    """True when an inversion gives an overlap: not NaN, and not ``m = lo = 0`` as a
    lower bound, which says the statistic fits every tabulated overlap."""
    return bool(np.isfinite(inv.m) and not (inv.lower_bound and inv.m == 0.0))


@dataclass
class _BandFit:
    """The corrected loss factor of one band and its variance-route overlap."""
    eta: float
    eta_lo: float
    eta_hi: float
    R: float               # B/(eta*f_c) at the central eta
    inv: object            # the MInversion at R
    informative: bool
    m_lo: float            # route 2's interval over R(eta_lo), R(eta) and R(eta_hi)
    m_hi: float
    settled: bool


def _fit_band(st, fc, B, count, kind, spacing, bands, alpha, tables):
    """Table-corrected loss factor and the variance inversion of one band.

    The loss factor solves ``eta = w/(f_c*q50(m(R), R))`` with
    ``R = B/(eta*f_c)``, where ``q50`` is the median width bias and ``m(R)``
    the variance route's overlap at ``R`` (the peak count's,
    ``count/B*eta*f_c``, when the variance gives none). The root is found
    in ``ln eta`` by ``brentq``, bracketed by the range of the table's bias
    and widened if needed. ``eta_lo`` and ``eta_hi`` solve the same equation
    with the 84th and 16th percentiles. Route 2's interval spans the
    inversions at ``R(eta_lo)``, ``R(eta)`` and ``R(eta_hi)``, and is open
    above when any of them is a lower bound. A percentile whose root cannot
    be bracketed takes the last iterate of up to ``MAX_ITER`` passes of the
    plain iteration, and ``settled`` is False.
    """
    nan = float('nan')
    kw = dict(kind=kind, spacing=spacing, bands=bands, tables=tables)
    w = st.w_hz
    x0 = math.log(w / fc)
    widths = _table(tables, kind, spacing, bands)['w']

    def invert(R):
        return invert_m(st.r, R, which='r', alpha=alpha, **kw)

    def target(x, qi):
        """``ln(w/(f_c*q))`` at ``eta = e^x``, ``q`` the ``qi``-th bias percentile."""
        eta = math.exp(x)
        R = B / (eta * fc)
        inv = invert(R)
        m = inv.m if _informative(inv) else count / B * eta * fc
        q = eta_bias(m, R, **kw)[qi]
        return math.log(w / (fc * q)) if q > 0 else nan

    def solve(qi):
        """``(ln eta, bracketed)`` for percentile ``qi``; ``ln eta`` None when nothing is finite."""
        q = np.asarray(widths[qi], dtype=float)
        if np.any(q > 0):
            a, b = x0 - math.log(np.nanmax(q)), x0 - math.log(np.nanmin(q[q > 0]))
            for _ in range(_WIDENINGS + 1):
                ga, gb = a - target(a, qi), b - target(b, qi)
                if ga * gb <= 0:                  # False when either is NaN
                    return brentq(lambda x: x - target(x, qi), a, b, xtol=_XTOL), True
                a, b = a - math.log(2), b + math.log(2)
        x, last = x0, None
        for _ in range(MAX_ITER):
            t = target(x, qi)
            if not math.isfinite(t):
                break
            step, x = abs(t - x), t
            last = x
            if step < math.log(1 + _SETTLE):
                break
        return last, False

    (x, ok), (x_lo, ok_lo), (x_hi, ok_hi) = solve(1), solve(2), solve(0)
    eta = w / fc if x is None else math.exp(x)
    eta_lo = nan if x_lo is None else math.exp(x_lo)
    eta_hi = nan if x_hi is None else math.exp(x_hi)
    R = B / (eta * fc)
    inv = invert(R)
    informative = _informative(inv)
    m_lo = m_hi = nan
    if informative:
        invs = [inv] + [invert(B / (e * fc)) for e in (eta_lo, eta_hi) if np.isfinite(e)]
        m_lo = min(v.lo for v in invs if np.isfinite(v.lo))
        m_hi = max(v.hi for v in invs if not np.isnan(v.hi))
        if any(v.lower_bound for v in invs):
            m_hi = math.inf
    return _BandFit(eta, eta_lo, eta_hi, R, inv, informative, m_lo, m_hi, ok and ok_lo and ok_hi)


def _from_peaks(line, k, fc, count, B):
    """Headline n from the peak count, ``count/B`` with ``count -/+ sqrt(count)``, and m from n."""
    root = math.sqrt(count)
    line.n[k], line.n_lo[k], line.n_hi[k] = count / B, max(count - root, 0.0) / B, (count + root) / B
    line.m[k] = line.n[k] * line.eta[k] * fc
    line.m_lo[k] = line.n_lo[k] * line.eta_lo[k] * fc
    line.m_hi[k] = line.n_hi[k] * line.eta_hi[k] * fc
    line.n_route[k] = line.m_route[k] = 'peaks'


def _estimate_line(line, f, Y, rows, fc, f_lo, f_hi, kind, spacing, bands, alpha, tables):
    """Fill ``line``'s per-band values: statistics, regime, routes 1, 2 and 4, headline values."""
    ratio = BAND_RATIOS[bands]
    R_min, R_max = tables['R_grid'][0], tables['R_grid'][-1]
    for k, (i0, i1) in enumerate(rows):
        c, B = fc[k], f_hi[k] - f_lo[k]
        finite = int(np.count_nonzero(np.isfinite(Y[i0:i1])))
        if finite >= MIN_BAND_BINS:
            st = band_statistics(f, Y, i0, i1, ratio, kind)
            line.n_bins[k] = st.n_bins
            line.r[k], line.s[k], line.Y_dir[k], line.hw_bins[k] = st.r, st.s, st.Y_dir, st.hw_bins
        else:
            line.n_bins[k] = finite
        if line.n_bins[k] < MIN_BAND_BINS:
            line.regime[k], line.reason[k] = 'empty', f'too few bins ({line.n_bins[k]} < {MIN_BAND_BINS})'
            continue
        # (the noise gates go here)
        if not np.isfinite(st.w_hz):
            line.regime[k] = 'empty'
            line.reason[k] = 'no measurable correlation width (noise, or no modes)'
            continue
        count = len(st.peaks)
        line.peak_count[k], line.n_peaks[k] = count, count / B
        if count < MIN_PEAKS and not line.fit_count[k] > 0:
            line.regime[k], line.reason[k] = 'empty', f'fewer than {MIN_PEAKS} peaks ({count})'
            continue
        if st.hw_bins < UNDER_RESOLVED_BINS:
            line.regime[k] = 'under-resolved'
            line.reason[k] = 'near the resolution limit'
            line.eta[k] = st.w_hz / c
            _from_peaks(line, k, c, count, B)
            continue

        fit = _fit_band(st, c, B, count, kind, spacing, bands, alpha, tables)
        eta, inv, R = fit.eta, fit.inv, fit.R
        line.eta[k], line.eta_lo[k], line.eta_hi[k] = eta, fit.eta_lo, fit.eta_hi
        if fit.informative:
            line.m_var[k], line.m_var_lo[k], line.m_var_hi[k] = inv.m, fit.m_lo, fit.m_hi
            line.n_var[k] = inv.m / (eta * c)
        m_peaks = line.n_peaks[k] * eta * c
        # separate only when the variance agrees: the peak count levels off below
        # SEPARATE_M at high overlap, where maxima merge
        apart = max(m_peaks, inv.m) < SEPARATE_M if fit.informative else m_peaks < SEPARATE_M
        if apart and fit.informative:
            why = (f'peaks are separate (m from the peak count {m_peaks:.2g} and from the '
                   f'variance {inv.m:.2g}, both < {SEPARATE_M:g})')
        elif apart:
            why = f'peaks are separate (m from the peak count {m_peaks:.2g} < {SEPARATE_M:g})'
        elif not fit.informative:
            why = ('no overlap from the variance: the statistic fits every tabulated overlap'
                   if inv.lower_bound else 'no overlap from the variance')
        elif not R_min <= R <= R_max:
            why = (f'R = {R:.3g} half-power widths per band is outside the calibration '
                   f'tables ({R_min:g} to {R_max:g})')
        elif not inv.in_domain:
            why = f"overlap below the calibration tables' smallest m ({tables['m_grid'][0]:g})"
        elif inv.m * R < MIN_EXPECTED_MODES:
            why = f'fewer than {MIN_EXPECTED_MODES} expected modes (N = m*R = {inv.m * R:.2g})'
        else:
            why = ''
        notes = [] if fit.settled else ['did not settle (no bracketed root; the last iterate is used)']
        if not why:
            line.regime[k] = 'statistical'
            line.m[k], line.m_lo[k], line.m_hi[k] = inv.m, fit.m_lo, fit.m_hi
            line.m_lower_bound[k] = inv.lower_bound
            line.n[k] = inv.m / (eta * c)
            line.n_lo[k] = fit.m_lo / (fit.eta_hi * c)
            line.n_hi[k] = fit.m_hi / (fit.eta_lo * c)
            line.m_route[k] = line.n_route[k] = 'variance'
        elif count >= MIN_PEAKS:
            line.regime[k] = 'separate'
            _from_peaks(line, k, c, count, B)
            notes.insert(0, why)
            if not apart:      # the peak count or the variance is at or above SEPARATE_M
                line.n_hi[k] = line.m_hi[k] = math.inf
                line.m_lower_bound[k] = True
                notes.insert(1, 'peaks may merge: n is a lower bound')
        else:
            line.regime[k] = 'empty'
            line.eta[k] = line.eta_lo[k] = line.eta_hi[k] = float('nan')
            notes.insert(0, why)
        line.reason[k] = '; '.join(notes)


def estimate_overlap(tf_data, channel=0, *, measurement_type='acc', frf_kind='auto',
                     bands='third-octave', f_range=None, spacing='wl', alpha=3.0,
                     band_decay=False, pooled=False, modal_data=None, modal_channel=None,
                     time_data=None) -> OverlapResult:
    """Estimate loss factor, modal overlap and modal density band by band.

    Each line's FRF column is multiplied by its ``channel_cal_factors``
    entry, as displayed, converted to mobility (``to_mobility``), and its
    kind decided on the bins of the band range: a point FRF has
    ``Re Y > 0`` on at least ``POINT_FRACTION`` of them; one with ``Re Y > 0``
    on at most ``1 - POINT_FRACTION`` is a point FRF of reversed polarity
    and is negated. Non-finite bins are dropped from every statistic.

    The bands are the IEC ladder ``bands`` inside ``f_range``. Each band's
    statistics come from ``_overlap_stats.band_statistics`` and its regime
    from the first rule that holds:

    1. fewer than ``MIN_BAND_BINS`` bins: 'empty';
    2. no measurable correlation width: 'empty';
    3. fewer than ``MIN_PEAKS`` peaks and no fitted modes: 'empty';
    4. correlation half-width under ``UNDER_RESOLVED_BINS`` bins:
       'under-resolved' (``eta = w/f_c``, uncorrected and with no interval;
       ``n`` from the peak count);
    5. otherwise ``eta`` is corrected for the width's bias: it is the root
       of ``eta = w/(f_c*q50(m(R), R))`` with ``R = B/(eta*f_c)`` (B the
       band width, ``q50`` the median of the table's width bias, ``m(R)``
       the variance route's overlap at ``R``, or the peak count's when the
       variance gives none), found by ``brentq`` in ``ln eta``. ``eta_lo``
       and ``eta_hi`` solve the same equation with the 84th and 16th
       percentiles, and the variance route's interval spans its inversions
       at ``R(eta_lo)``, ``R(eta)`` and ``R(eta_hi)`` (open above when any is
       a lower bound). When a root cannot be bracketed, "did not settle" is
       noted and the last of ``MAX_ITER`` plain iterations is used. Then:
       'separate' when the peak count's ``n_peaks*eta*f_c`` and the
       variance's ``m`` (when it gives one) are both below ``SEPARATE_M``;
       'statistical' when the variance gives ``m``, ``R`` lies in the
       tables, ``m`` is not below them and ``m*R >= MIN_EXPECTED_MODES``;
       else 'separate' with the peak count as a lower bound (the peaks may
       merge), or 'empty' with fewer than ``MIN_PEAKS`` peaks, with the
       reason.

    Headline values: a 'statistical' band takes ``m`` from the variance
    route and ``n = m/(eta*f_c)``, with ``n_lo = m_lo/(eta_hi*f_c)`` and
    ``n_hi = m_hi/(eta_lo*f_c)``; a lower-bound ``m`` sets ``m_lower_bound``
    and makes ``n_hi`` inf. A 'separate' or 'under-resolved' band takes
    ``n = count/B`` from the peak count, with the interval
    ``count -/+ sqrt(count)``, and ``m = n*eta*f_c``, whose interval
    multiplies the ends of the intervals of ``n`` and ``eta``; when it is
    a lower bound, ``n_hi`` and ``m_hi`` are inf and ``m_lower_bound`` is
    set. An 'empty' band has no headline values.

    Returns an ``OverlapResult``.

    Args:
        tf_data: a TfData, or a list of ``(TfData, channel)`` lines.
        channel: the TfData column, when ``tf_data`` is one TfData.
        measurement_type: what the FRF measures, 'acc', 'vel' or 'dsp'; 'auto' takes the type a point FRF suggests (``suggest_measurement_type``), else 'acc'.
        frf_kind: 'auto' to detect point or transfer, or 'point' or 'transfer' to force it.
        bands: 'octave' or 'third-octave'.
        f_range: ``(f_lo, f_hi)`` in Hz, or None for the first bin with UNDER_RESOLVED_BINS bins per half-power width at eta = 0.001 (``3*df/0.001``) up to ``0.45*fs``, fs = 2*f[-1]; from the first positive bin instead when that range holds no whole band; with several lines, the span of their ranges.
        spacing: natural-frequency spacing model of the tables, one of 'wl', 'random' or 'even'.
        alpha: kurtosis of the mode shapes; 3 for Gaussian shapes.
        band_decay: not implemented yet; must be False.
        pooled: not implemented yet; must be False.
        modal_data: not implemented yet; must be None.
        modal_channel: not used yet.
        time_data: not implemented yet; must be None.

    Raises:
        ValueError: an unknown ``measurement_type``, ``frf_kind``, ``bands``
            or ``spacing``, or a line whose frequency axis is not uniform.
        NotImplementedError: ``band_decay``, ``pooled``, ``modal_data`` or
            ``time_data`` is set.
        RuntimeError: the calibration tables are for another estimator version.
    """
    for name, value, known in (('measurement_type', measurement_type, _TYPES + ('auto',)),
                               ('frf_kind', frf_kind, _FRF_KINDS),
                               ('bands', bands, tuple(BAND_RATIOS)),
                               ('spacing', spacing, SPACINGS)):
        if value not in known:
            raise ValueError(f"{name} must be one of {known}, got {value!r}")
    pending = [name for name, on in (('band_decay', band_decay), ('pooled', pooled),
                                     ('modal_data', modal_data is not None),
                                     ('time_data', time_data is not None)) if on]
    if pending:
        raise NotImplementedError(f"estimate_overlap: {', '.join(pending)} not implemented yet")
    tables = load_tables()

    specs = _line_specs(tf_data, channel)
    data = [(label, *_axis_and_frf(tf, ch, label)) for tf, ch, label in specs]
    if f_range is None:
        ranges = [_default_range(f, df, bands) for _, f, df, _ in data]
        f_range = (min(r[0] for r in ranges), max(r[1] for r in ranges))
    f_range = (float(f_range[0]), float(f_range[1]))
    tab = acoustics.band_table(bands, *f_range)
    fc, f_lo, f_hi = (np.array(tab[key], dtype=float) for key in ('centre', 'lower', 'upper'))
    span = (f_lo[0], f_hi[-1]) if fc.size else f_range

    lines, inputs = [], []
    for label, f, df, H in data:
        sel = (f >= span[0]) & (f < span[1])
        suggested = suggest_measurement_type(H[sel])
        mt = measurement_type
        if mt == 'auto':
            mt = suggested if suggested is not None and frf_kind != 'transfer' else 'acc'
        Y = to_mobility(f, H, mt)
        found, fraction = detect_kind(Y[sel])
        kind = {'auto': found, 'transfer': 'transfer',
                'point': 'point-reversed' if found == 'point-reversed' else 'point'}[frf_kind]
        flipped = kind == 'point-reversed'
        if flipped:
            Y, kind = -Y, 'point'
        rows = [(int(np.searchsorted(f, lo, side='left')), int(np.searchsorted(f, hi, side='left')))
                for lo, hi in zip(f_lo, f_hi)]
        line = _blank_line(fc.size, label=label, kind=kind, kind_fraction=fraction,
                           polarity_flipped=flipped, measurement_type=mt,
                           suggested_type=suggested)
        _estimate_line(line, f, Y, rows, fc, f_lo, f_hi, kind, spacing, bands, alpha, tables)
        lines.append(line)
        inputs.append({'f': f, 'Y': Y, 'kind': kind, 'rows': rows})

    settings = {'measurement_type': measurement_type, 'frf_kind': frf_kind, 'bands': bands,
                'f_range': list(f_range), 'spacing': spacing, 'alpha': float(alpha),
                'band_decay': bool(band_decay), 'pooled': bool(pooled),
                'estimator_version': ESTIMATOR_VERSION}
    return OverlapResult(fc, f_lo, f_hi, bands, settings, lines, None,
                         _inputs={'lines': inputs})
