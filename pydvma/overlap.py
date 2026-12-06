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

A calibrated point FRF also gives the mass ``M = n/(4*Re<Y>)`` (Woodhouse &
Langley 2012, Eq 10), when its TF unit is a motion per newton
(``motion_per_newton``); a band's mass is shown only when its interval is
within a factor ``MASS_MAX_SPREAD``. A line whose kind the signs of ``Re Y``
leave in doubt (between ``KIND_UNDECIDED_FRACTION`` and ``POINT_FRACTION``)
is read as transfer and flagged ``kind_undecided``.

Each band is given one of the ``REGIMES``, which says which route its
headline values come from:

- ``'statistical'``: enough modes overlap for the variance route; ``m`` from
  route 2 and ``n = m/(eta*f)``.
- ``'undecided'``: as 'statistical', with the same values, but the
  overlap's interval reaches below ``SEPARATE_M``, so the peaks may be
  separate.
- ``'separate'``: the peaks are separate, or too few modes are expected for
  the variance route; ``n`` from the peak count (from the fitted count when
  there are fewer than ``MIN_PEAKS`` peaks and fitted modes) and
  ``m = n*eta*f``.
- ``'under-resolved'``: the raw correlation half-width ``w`` is under
  ``UNDER_RESOLVED_BINS`` bins; ``eta`` is the raw ``w/f_c`` and ``n`` comes
  from the peak count (or the fitted count, as for 'separate'). The gate
  judges the raw width (see ``UNDER_RESOLVED_BINS`` for why).
- ``'empty'``: too few bins, no measurable correlation width, or too few
  peaks; no headline values.
- ``'noise'``: the band is at the noise floor, by a time record or a
  coherence; or, with neither to tell, the variance reads at the top of the
  tables, which noise, a smooth mode-free stretch and a high overlap all
  give (a transfer FRF's statistic gets there by m of about 3 at R = 10).
  No headline values.

Several FRFs of one structure are estimated each, and with ``pooled=True``
also together: the fluctuation statistics are the medians over the lines
(the calibration curves are medians), the correlation is their mean, and
the overlap's interval comes from a bootstrap over the lines. The pooled
band's regime is the lines' majority, an 'undecided' line voting as
'statistical'. ``evidence`` returns the arrays behind one band's estimate
(correlation, calibration curve, peaks) for the app's evidence view.
``looks_like_impulse`` says whether a force record is an impulse test (the
time record the noise gate needs), and ``line_mobility`` returns the
frequency axis and the mobility a line's estimate used.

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
import operator
from dataclasses import dataclass, field, fields, is_dataclass, replace

import numpy as np
from scipy.optimize import brentq
from scipy.signal import detrend

from . import acoustics
from .analysis import DECAY_TAIL_FRACTION, calculate_damping_by_band
from ._overlap_calib import (BAND_RATIOS, HW_GEN, MInversion, _float_array, _interp_last, _solve,
                             _table, alpha_scale, eta_bias, invert_m, load_tables)
from ._overlap_sim import SPACINGS, synthetic_frf
from .datastructure import TimeData
from .options import MySettings
from ._overlap_stats import (_MIN_FIT_AMP, _RHO_AMP_SIGMAS, _RHO_HALF, ESTIMATOR_VERSION,
                             BandStats, _band_fields, _fit_width, _lorentzian, band_snr,
                             band_statistics, detect_kind, suggest_measurement_type, to_mobility)

MIN_BAND_BINS = 32
"""Fewest finite bins a band needs; below it the band is 'empty'."""

CONSTANT_RUN_BINS = 100
"""Shortest run of consecutive identical complex FRF values that is dropped as a fill
(a placeholder, not data): its bins are NaN before the type and kind votes and every
band statistic. A shorter run is read as data."""

UNDER_RESOLVED_BINS = 3.0
"""Fewest frequency bins in the RAW correlation half-width ``w`` before a band
is 'under-resolved'.

At small R (half-power widths per band) the raw width under-reads the true
one (``w_est/w_true`` about 0.35 at R of about 10), so a heavily damped band
(R below about 20) needs roughly 9 or more bins per half-power width to pass.
Correcting the width first would admit unresolved bands, whose coarse grid
inflates the raw width, with ``eta`` several times too high."""

NOISE_MARGIN_DB = 10.0
"""A band whose mean ``|Y|^2`` is within this many dB of the noise floor is
'noise'."""

COHERENCE_MIN = 0.8
"""A band whose median coherence is below this is 'noise'."""

POINT_FRACTION = 0.9
"""Fraction of bins with ``Re Y > 0`` that classes an FRF as a point FRF
(at most ``1 - POINT_FRACTION`` classes it as a point FRF of reversed
polarity)."""

KIND_UNDECIDED_FRACTION = 0.6
"""With ``frf_kind='auto'``, a line classed 'transfer' whose fraction of bins with
``Re Y > 0`` is at least this, or at most ``1 - KIND_UNDECIDED_FRACTION``, is
flagged ``kind_undecided``: it leans to a point FRF (or a reversed one) without
reaching ``POINT_FRACTION``. It is still read as transfer."""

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

MASS_MAX_SPREAD = 4.0
"""Widest mass interval shown, as the ratio ``M_hi/M_lo``; a band whose mass
interval is wider (or open at either end) has its mass hidden (NaN), with the
reason."""

MAX_ITER = 5
"""Not a limit on the corrected loss factor, which ``estimate_overlap``
finds as the root of its fixed-point equation with a bracketing solver.
Used only when no root can be bracketed: then at most this many passes of
the plain iteration ``eta -> R -> m -> eta`` give the value, noted as "did
not settle"."""

BOOTSTRAP_DRAWS = 500
"""Bootstrap draws for the intervals that resample modes or lines."""

IMPULSE_TOP_FRACTION = 0.01
"""Fraction of a force record's loudest samples ``looks_like_impulse`` tests."""

IMPULSE_ENERGY_SHARE = 0.5
"""Share of a record's energy those loudest samples must hold to be an impulse."""

T60_ETA = 3 * math.log(10) / math.pi
"""Loss factor from a reverberation time: ``eta = T60_ETA / (f*T60)``."""

REGIMES = ('statistical', 'undecided', 'separate', 'under-resolved', 'empty', 'noise')
"""Band regimes; see the module docstring for each. The order breaks ties in the
pooled result's majority vote: of regimes with equal counts, the first listed wins.
The vote counts a line's 'undecided' as 'statistical' (both carry a variance ``m``)."""

_TYPES = ('acc', 'vel', 'dsp')
_FRF_KINDS = ('auto', 'point', 'transfer')
_TOP_FRACTION = 0.45   # default upper limit, as a fraction of fs
_SETTLE = 0.01         # the fallback iteration stops when eta changes by less than this fraction
_XTOL = 1e-4           # root tolerance in ln(eta)
_WIDENINGS = 4         # times the root bracket is widened (by a factor 2 each side) before giving up
_COHERENCE_ONE = 0.999 # coherence at or above this everywhere is one frame's: it says nothing
_GRAVITY = 9.80665     # m/s² per g
# Motion over N that a TF unit may name: the motion's kind and its SI scale.
_MOTIONS = {'m': ('dsp', 1.0), 'm/s': ('vel', 1.0), 'm/s²': ('acc', 1.0), 'm/s2': ('acc', 1.0),
            'm/s^2': ('acc', 1.0), 'g': ('acc', _GRAVITY)}
_MOTION_WORDS = {'dsp': 'displacement', 'vel': 'velocity', 'acc': 'acceleration'}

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
        label: the line's name, ``test_name`` or ``'line <i>'``, with ``' ch<k>'`` for a multi-column TfData; ``'pooled'`` for the pooled result.
        kind: 'point' or 'transfer', the kind the statistics and tables use.
        kind_fraction: fraction of finite bins with ``Re Y > 0``, before any flip, over the band range outside the bands the noise gates mark 'noise'.
        kind_undecided: True when ``frf_kind`` was 'auto' and the line, classed 'transfer', has a ``kind_fraction`` of at least ``KIND_UNDECIDED_FRACTION`` or at most ``1 - KIND_UNDECIDED_FRACTION``: it may be a point FRF that misses ``POINT_FRACTION``. It is still read as transfer (transfer tables, no route 3, no mass), and ``mass_reason`` says so. For the pooled result, True when any line's is.
        polarity_flipped: True when the line read as a point FRF of reversed polarity and ``Y`` was negated.
        measurement_type: what the FRF measures, 'acc', 'vel' or 'dsp', as used.
        suggested_type: the measured-as type a point FRF's signs suggest, or None.
        regime: one of ``REGIMES`` per band.
        reason: why the band has its regime, with any notes and cautions; for a 'statistical' or 'undecided' band, which statistic set ``m`` (``estimate_overlap`` lists them), and for an 'undecided' one the interval that reaches below ``SEPARATE_M``.
        n_bins: bins used in the band's statistics.
        hw_bins: raw correlation half-width ``w`` in bins (the 'under-resolved' gate judges it).
        eta: loss factor, table-corrected (raw ``w/f_c`` when 'under-resolved').
        eta_lo: lower end of the loss factor's interval.
        eta_hi: upper end of the loss factor's interval.
        eta_decay: loss factor from the band decay (route 5).
        eta_decay_trusted: True where the band decay fit is trusted.
        m: headline modal overlap.
        m_lo: lower end of the overlap's interval.
        m_hi: upper end of the overlap's interval; inf when ``m`` is a lower bound.
        m_lower_bound: True where ``m`` is a lower bound.
        m_route: route of the headline overlap, 'variance', 'peaks' or 'fit' ('' when none).
        m_var: overlap from the fluctuation variance (route 2).
        m_var_lo: lower end of ``m_var``'s interval.
        m_var_hi: upper end of ``m_var``'s interval.
        m_reim: overlap from the Re+Im statistic (route 3).
        m_reim_lo: lower end of ``m_reim``'s interval.
        m_reim_hi: upper end of ``m_reim``'s interval.
        n: headline modal density in modes per Hz.
        n_lo: lower end of the density's interval.
        n_hi: upper end of the density's interval.
        n_route: route of the headline density, 'variance', 'peaks' or 'fit' ('' when none).
        n_var: density from the variance route, ``m_var/(eta*f_c)``.
        n_reim: density from the Re+Im route, ``m_reim/(eta*f_c)``.
        n_peaks: density from the peak count, ``peak_count/(f_hi - f_lo)``.
        peak_count: counted peaks in the band.
        n_fit: density of fitted modes.
        eta_fit: mean loss factor of the fitted modes.
        fit_count: fitted modes in the band.
        M: mass in kg, from a calibrated point FRF; NaN where the mass interval is wider than ``MASS_MAX_SPREAD`` (hidden, with the reason).
        M_lo: lower end of the mass's interval.
        M_hi: upper end of the mass's interval.
        mass_reason: why the line has no mass: it cannot give one (not a point FRF, or a kind left undecided; no TF unit; a unit that is not the measured-as type), or no band gives one (no density, ``Re<Y>`` not positive, or no mass interval within ``MASS_MAX_SPREAD``); '' when some band has a mass. A band with a density ``n`` but no mass says why in its ``reason``; an 'empty' or 'noise' band has no ``n``.
        Y_dir: band mean of the sliding direct field, complex.
        r: fluctuation variance statistic of ``band_statistics``.
        s: Re+Im statistic of ``band_statistics`` (point FRF only).
        snr_db: band mean of the sliding mean of ``|Y|^2`` over that of the time record's noise floor, in dB (``band_snr``).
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
    kind_undecided: bool = False     # last: the only field with a default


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
        pooled: the lines pooled into one ``LineResult`` labelled 'pooled' when ``estimate_overlap`` ran with ``pooled=True``, else None; ``estimate_overlap`` says what it holds.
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


def _is_tf(x):
    """True for a TfData-like object (it has ``tf_data`` and ``freq_axis``)."""
    return hasattr(x, 'tf_data') and hasattr(x, 'freq_axis')


def _line_specs(tf_data, channel):
    """``[(TfData, column, label)]`` for one TfData, one bare ``(TfData, channel)``
    tuple, or a list of ``(TfData, channel)`` lines (a bare TfData item takes
    ``channel``).

    Raises:
        TypeError: an item that is not a TfData or a ``(TfData, channel)`` pair, or a
            channel that is not an integer.
        ValueError: a channel that is not a column of its TfData.
    """
    if isinstance(tf_data, tuple) and len(tf_data) == 2 and _is_tf(tf_data[0]) \
            and not _is_tf(tf_data[1]):
        items = [tf_data]                       # one line, (TfData, channel)
    elif isinstance(tf_data, (list, tuple)):
        items = [it if isinstance(it, (list, tuple)) else (it, channel) for it in tf_data]
    else:
        items = [(tf_data, channel)]
    out = []
    for i, item in enumerate(items):
        if len(item) != 2 or not _is_tf(item[0]):
            what = type(item[0] if isinstance(item, (list, tuple)) and len(item) == 2
                        else item).__name__
            raise TypeError(f"tf_data must be a TfData or a list of (TfData, channel) lines; "
                            f"line {i} is {what}")
        tf, ch = item
        try:
            ch = operator.index(ch)
        except TypeError:
            raise TypeError(f"line {i}'s channel must be an integer, got {ch!r}") from None
        label = getattr(tf, 'test_name', None) or f'line {i}'
        shape = np.shape(tf.tf_data)
        n_cols = shape[1] if len(shape) == 2 else 1
        if n_cols > 1:
            label += f' ch{ch}'
        if not 0 <= ch < n_cols:
            raise ValueError(f"channel {ch} is not a column of {label!r} ({n_cols} "
                             f"column{'s' if n_cols != 1 else ''})")
        out.append((tf, ch, label))
    return out


def _cal_factor(tf, ch):
    """The line's ``channel_cal_factors`` entry, 1 when there are none."""
    cal = tf.channel_cal_factors
    return 1.0 if cal is None else float(np.asarray(cal, dtype=float).ravel()[ch])


def _axis_and_frf(tf, ch, label):
    """The frequency axis, its step and the calibrated FRF column of one line.

    Raises:
        ValueError: the axis has fewer than two bins or is not uniform.
    """
    f = np.asarray(tf.freq_axis, dtype=float).ravel()
    H = np.asarray(tf.tf_data)
    H = (H[:, ch] if H.ndim == 2 else H).astype(complex) * _cal_factor(tf, ch)
    df = (f[-1] - f[0]) / (f.size - 1) if f.size >= 2 else float('nan')
    if not df > 0 or np.ptp(np.diff(f)) > 1e-6 * df:
        raise ValueError(f"estimate_overlap needs a uniform frequency axis; {label!r} has "
                         f"{f.size} bins that are not evenly spaced (a BLA estimate keeps "
                         "only its excited bins)")
    return f, df, H


def _fill_mask(H):
    """True on the bins of every run of at least ``CONSTANT_RUN_BINS`` consecutive
    identical values of ``H`` (NaN never equals NaN, so NaN bins start no run)."""
    H = np.asarray(H)
    mask = np.zeros(H.size, dtype=bool)
    if H.size < CONSTANT_RUN_BINS:
        return mask
    same = np.concatenate(([0], (H[1:] == H[:-1]).astype(np.int8), [0]))
    edges = np.flatnonzero(np.diff(same))       # same[s:e] True: bins s to e are equal
    for s, e in zip(edges[0::2], edges[1::2]):
        if e - s + 1 >= CONSTANT_RUN_BINS:
            mask[s:e + 1] = True
    return mask


def _note_fill(line, rows, fill):
    """Add to each band's reason how many of its bins were a fill (``_fill_mask``)."""
    for k, (i0, i1) in enumerate(rows):
        n = int(np.count_nonzero(fill[i0:i1]))
        if n:
            note = f'{n} bins dropped: constant values (a fill), not data'
            line.reason[k] = f'{line.reason[k]}; {note}' if line.reason[k] else note


def _default_range(axes, bands):
    """Default ``(f_lo, f_hi)`` over the frequency axes ``axes`` of the lines.

    ``f_hi`` is the largest ``0.45*fs`` over the axes, fs = 2*f[-1]. ``f_lo``
    is the lower edge of the lowest band of the ``bands`` ladder below
    ``f_hi`` that holds at least ``MIN_BAND_BINS`` bins of the finest axis
    (the smallest step), so the per-band gates judge the resolution; when
    no band holds that many, the first positive bin of the finest axis.
    """
    top = max(_TOP_FRACTION * 2.0 * float(f[-1]) for f in axes)
    f = min(axes, key=lambda a: (a[-1] - a[0]) / (a.size - 1))
    tab = acoustics.band_table(bands, 0.0, top)
    for lo, hi in zip(tab['lower'], tab['upper']):
        n = np.searchsorted(f, hi, side='left') - np.searchsorted(f, lo, side='left')
        if n >= MIN_BAND_BINS:
            return lo, top
    pos = f[f > 0]
    return (float(pos[0]) if pos.size else top), top


def _informative(inv):
    """True when an inversion gives an overlap: not NaN, and not ``m = lo = 0`` as a
    lower bound, which says the statistic fits every tabulated overlap."""
    return bool(np.isfinite(inv.m) and not (inv.lower_bound and inv.m == 0.0))


def _span(invert, inv, B, fc, etas):
    """``(lo, hi)`` of an informative inversion ``inv`` together with ``invert`` at
    ``R = B/(eta*fc)`` for each finite eta of ``etas``: the smallest ``lo`` and the
    largest ``hi``, and ``hi`` inf when any of them is a lower bound."""
    invs = [inv] + [invert(B / (e * fc)) for e in etas if np.isfinite(e)]
    lo = min(v.lo for v in invs if np.isfinite(v.lo))
    hi = max(v.hi for v in invs if not np.isnan(v.hi))
    return lo, (math.inf if any(v.lower_bound for v in invs) else hi)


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


def _fit_band(st, fc, B, count, kind, spacing, bands, alpha, tables, *, invert=None):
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

    ``invert``, a function of ``R`` returning an ``MInversion``, replaces the
    variance route's ``invert_m`` of ``st.r`` (a pooled band reads a median
    over lines off the median curve).
    """
    nan = float('nan')
    kw = dict(kind=kind, spacing=spacing, bands=bands, tables=tables)
    w = st.w_hz
    x0 = math.log(w / fc)
    widths = _table(tables, kind, spacing, bands)['w']

    if invert is None:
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
        m_lo, m_hi = _span(invert, inv, B, fc, (eta_lo, eta_hi))
    return _BandFit(eta, eta_lo, eta_hi, R, inv, informative, m_lo, m_hi, ok and ok_lo and ok_hi)


def _from_peaks(line, k, fc, count, B):
    """Headline n from the peak count, ``count/B`` with ``count -/+ sqrt(count)``, and m from n.

    With fewer than ``MIN_PEAKS`` peaks and fitted modes in the band, the
    fitted count stands in for the peak count and the route is 'fit'.
    """
    route = 'peaks'
    if count < MIN_PEAKS and line.fit_count[k] > 0:
        count, route = int(line.fit_count[k]), 'fit'
    root = math.sqrt(count)
    line.n[k], line.n_lo[k], line.n_hi[k] = count / B, max(count - root, 0.0) / B, (count + root) / B
    line.m[k] = line.n[k] * line.eta[k] * fc
    line.m_lo[k] = line.n_lo[k] * line.eta_lo[k] * fc
    line.m_hi[k] = line.n_hi[k] * line.eta_hi[k] * fc
    line.n_route[k] = line.m_route[k] = route


def _reim(line, k, s, fit, fc, B, spacing, bands, alpha, tables):
    """Route 3 of a 'statistical' point band: ``m_reim`` from the Re+Im statistic ``s``
    at route 2's ``R`` values, with route 2's interval rule, and ``n_reim`` from it."""
    def invert(R):
        return invert_m(s, R, which='s', kind='point', spacing=spacing, bands=bands,
                        alpha=alpha, tables=tables)

    inv = invert(fit.R)
    if _informative(inv):
        lo, hi = _span(invert, inv, B, fc, (fit.eta_lo, fit.eta_hi))
        line.m_reim[k], line.m_reim_lo[k], line.m_reim_hi[k] = inv.m, lo, hi
        line.n_reim[k] = inv.m / (fit.eta * fc)


def _noise_y2(tf, ch, td, f, mt, label):
    """The noise floor of ``|Y|^2`` on ``f`` from the line's time record.

    The response column is ``settings.ch_out_set[ch]`` (``ch + 1`` without
    it), the force column ``settings.ch_in`` (0 without it). The noise power
    is the DFT of the response's last ``DECAY_TAIL_FRACTION`` of the record,
    with its linear trend removed, scaled to the whole record's DFT, over the
    force's ``|F|^2``; it is read at the record's DFT bin nearest each ``f``
    and converted like ``Y``. The trend goes because the cut-off tail would
    spread a DC offset or a settling drift over every bin as a sinc, where
    the whole record's DFT keeps an offset in bin 0.
    """
    s = tf.settings
    out_set = getattr(s, 'ch_out_set', None)
    col = int(np.ravel(out_set)[ch]) if out_set is not None else ch + 1
    ch_in = getattr(s, 'ch_in', None)
    ch_in = 0 if ch_in is None else int(ch_in)
    x = np.asarray(td.time_data, dtype=float).reshape(len(td.time_data), -1)
    if not (0 <= col < x.shape[1] and 0 <= ch_in < x.shape[1]):
        raise ValueError(f"the time record for {label!r} has {x.shape[1]} channels; "
                         f"the line needs response {col} and force {ch_in}")
    N = x.shape[0]
    n_tail = max(1, int(round(DECAY_TAIL_FRACTION * N)))
    tail = detrend(x[-n_tail:, col], type='linear')
    noise = np.abs(np.fft.rfft(tail, n=N)) ** 2 * (N / n_tail)
    force = np.abs(np.fft.rfft(x[:, ch_in])) ** 2
    with np.errstate(divide='ignore', invalid='ignore'):
        nH2 = noise / force
    kf = np.rint(f * N / float(td.settings.fs))
    on = np.isfinite(kf) & (kf >= 0) & (kf < nH2.size)
    out = np.full(f.size, np.nan)
    out[on] = nH2[kf[on].astype(int)]
    return np.abs(to_mobility(f, np.sqrt(out) * _cal_factor(tf, ch), mt)) ** 2


def _usable_coherence(tf, ch, n_bins, label):
    """The line's coherence column, or None when there is none or it is at least
    ``_COHERENCE_ONE`` everywhere (one frame's coherence is 1 and says nothing).

    Raises:
        ValueError: the coherence has no column ``ch``, or not ``n_bins`` bins.
    """
    c = getattr(tf, 'tf_coherence', None)
    if c is None:
        return None
    c = np.asarray(c, dtype=float)
    if c.ndim == 2:
        if not 0 <= ch < c.shape[1]:
            raise ValueError(f"the coherence of {label!r} has {c.shape[1]} columns; the line is "
                             f"column {ch}")
        c = c[:, ch]
    else:
        c = c.ravel()
    if c.size != n_bins:
        raise ValueError(f"the coherence of {label!r} has {c.size} bins for {n_bins} frequency "
                         "bins")
    finite = c[np.isfinite(c)]
    return c if np.any(finite < _COHERENCE_ONE) else None


def _noise_gates(f, Y, noise_Y2, coherence, rows, ratio):
    """``snr_db`` per band (``band_snr``) and why each band is 'noise' ('' when it is not).

    Only bands with at least ``MIN_BAND_BINS`` kept rows are gated (the rest
    are 'empty' first). Neither gate depends on the FRF's kind or polarity.
    """
    snr = np.full(len(rows), np.nan)
    why = [''] * len(rows)
    if noise_Y2 is None and coherence is None:
        return snr, why
    for k, (i0, i1) in enumerate(rows):
        n, snr_db = band_snr(f, Y, noise_Y2, i0, i1, ratio)
        if n < MIN_BAND_BINS:
            continue
        snr[k] = snr_db
        reasons = []
        if snr_db < NOISE_MARGIN_DB:
            reasons.append(f"within {NOISE_MARGIN_DB:g} dB of the record's noise floor")
        if coherence is not None:
            cb = coherence[i0:i1]
            cb = cb[np.isfinite(cb)]
            if cb.size and np.median(cb) < COHERENCE_MIN:
                reasons.append(f'coherence below {COHERENCE_MIN:g}')
        why[k] = '; '.join(reasons)
    return snr, why


def _signal_bins(sel, rows, why):
    """The in-range bins ``sel`` outside the rows of 'noise' bands; all of ``sel`` when
    no band is 'noise' or no bin is left."""
    if not any(why):
        return sel
    use = sel.copy()
    for (i0, i1), reason in zip(rows, why):
        if reason:
            use[i0:i1] = False
    return use if use.any() else sel


def _resolve_type(suggested, frf_kind, fallback):
    """The measured-as type 'auto' resolves to: the suggested one (a point FRF's),
    unless the kind is forced to 'transfer', else ``fallback``."""
    return suggested if suggested is not None and frf_kind != 'transfer' else fallback


def _fit_modes(modal_data, channel):
    """``(fn, zeta, c)`` of a ModalData for one channel: Hz, damping ratios, ``a*cos(p)``.

    A ModalData with no modes (no ``fn`` yet, or every mode deleted) gives empty
    arrays: no fitted modes. Raises ValueError when ``channel`` is not a
    channel of a fit that has modes.
    """
    if getattr(modal_data, 'fn', None) is None or not len(getattr(modal_data, 'M', [])):
        empty = np.zeros(0)
        return empty, empty, empty
    fn = np.atleast_1d(np.asarray(modal_data.fn, dtype=float))
    zn = np.atleast_1d(np.asarray(modal_data.zn, dtype=float))
    if not fn.size:
        return fn, zn, fn
    an = np.asarray(modal_data.an, dtype=float).reshape(fn.size, -1)
    pn = np.asarray(modal_data.pn, dtype=float).reshape(fn.size, -1)
    if not 0 <= channel < an.shape[1]:
        raise ValueError(f"modal_channel {channel} is not a channel of modal_data "
                         f"({an.shape[1]} channels)")
    return fn, zn, an[:, channel] * np.cos(pn[:, channel])


def _fill_fit(line, fit, f_lo, f_hi):
    """Fill ``n_fit``, ``eta_fit`` and ``fit_count`` in the bands the fit spans."""
    fn, zn, _ = fit
    if not fn.size:
        return
    for k in range(len(f_lo)):
        if f_lo[k] < fn.min() or f_hi[k] > fn.max():
            continue
        inside = (fn >= f_lo[k]) & (fn < f_hi[k])
        line.fit_count[k] = inside.sum()
        line.n_fit[k] = inside.sum() / (f_hi[k] - f_lo[k])
        line.eta_fit[k] = 2 * zn[inside].mean() if inside.any() else float('nan')


def _fill_alpha(line, fit):
    """Fill ``alpha_fit``, its 16/84 percentile bootstrap interval and mode count.

    ``alpha`` is ``mean(c^2)/mean(c)^2`` for a point FRF and
    ``sqrt(mean(c^4)/mean(c^2)^2)`` for a transfer FRF, over the modes'
    signed real constants ``c``; NaN with fewer than 4 modes. A report
    only: it is never fed back into the estimate.
    """
    c = fit[2]
    line.alpha_fit_modes = int(c.size)
    if c.size < 4:
        return

    def alpha(x):
        if line.kind == 'point':
            return np.mean(x ** 2) / np.mean(x) ** 2
        return math.sqrt(np.mean(x ** 4) / np.mean(x ** 2) ** 2)

    with np.errstate(all='ignore'):
        line.alpha_fit = float(alpha(c))
        rng = np.random.default_rng(0)
        draws = np.array([alpha(c[rng.integers(0, c.size, c.size)])
                          for _ in range(BOOTSTRAP_DRAWS)])
    draws = draws[np.isfinite(draws)]
    if draws.size:
        line.alpha_fit_lo, line.alpha_fit_hi = (float(v) for v in np.percentile(draws, [16, 84]))


def _settle(line, k, fit, s, count, fc, B, kind, spacing, bands, alpha, tables, *,
            referenced, lines=1, statistical=True, note='', pooled=False):
    """Rule 6 of ``estimate_overlap`` for a band whose loss factor ``fit`` holds.

    Fills the variance route's values, the regime ('statistical',
    'undecided', 'separate', 'noise' or 'empty'), the headline values, and
    route 3 for a point FRF. ``count`` peaks were counted over ``lines``
    bands of width ``B`` (the pooled lines' bands together); ``statistical``
    False keeps the band from 'statistical' and 'undecided'; ``referenced``
    False says there was no noise reference (no time record and no usable
    coherence), so a would-be 'statistical' band whose ``m`` is a lower
    bound at the top of the tables is 'noise'; ``note`` leads the reason;
    ``pooled`` True says the statistic is the median over the lines. A
    would-be 'statistical' band whose interval reaches below ``SEPARATE_M``
    is 'undecided', with every value kept. A 'statistical' or 'undecided'
    band's reason says which statistic set ``m`` and whether it is a lower
    bound, and cautions that the loss factor may read high when the raw
    half-width ``line.hw_bins[k]`` is under ``HW_GEN`` bins.
    """
    R_min, R_max = tables['R_grid'][0], tables['R_grid'][-1]
    m_top = tables['m_grid'][-1]
    eta, inv, R = fit.eta, fit.inv, fit.R
    line.eta[k], line.eta_lo[k], line.eta_hi[k] = eta, fit.eta_lo, fit.eta_hi
    if fit.informative:
        line.m_var[k], line.m_var_lo[k], line.m_var_hi[k] = inv.m, fit.m_lo, fit.m_hi
        line.n_var[k] = inv.m / (eta * fc)
    m_peaks = line.n_peaks[k] * eta * fc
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
    if not why and statistical and not referenced and inv.lower_bound and inv.m >= m_top:
        # noise, a smooth mode-free stretch and a high overlap all read here, and with no
        # time record or coherence nothing tells them apart; the reading stays
        line.regime[k] = 'noise'
        line.eta[k] = line.eta_lo[k] = line.eta_hi[k] = float('nan')
        notes = [f'noise, no modes, or a high overlap: m reads at the top of the tables '
                 f'({m_top:g}) and there is no time record or coherence to tell']
    elif not why and statistical:
        line.regime[k] = 'statistical'
        what = 'Re Y' if kind == 'point' else '|Y|^2'
        how = (f'm from the median over the lines of the variance of {what}' if pooled
               else f'm from the variance of {what}')
        if inv.lower_bound:
            how += ', a lower bound (the statistic reaches the flat part of the calibration curve)'
        notes.insert(0, how)
        if fit.m_lo < SEPARATE_M:        # the interval reaches separate peaks: values kept
            line.regime[k] = 'undecided'
            notes.insert(1, f"undecided: the overlap's interval reaches below {SEPARATE_M:g} "
                            f'(m {inv.m:.2g}, 16–84 % {fit.m_lo:.2g}–{fit.m_hi:.2g}), so the '
                            'peaks may be separate')
        if line.hw_bins[k] < HW_GEN:     # passed the raw gate on a width that read high
            notes.append(f'near the resolution limit (raw half-width {line.hw_bins[k]:.1f} bins '
                         f'< {HW_GEN:g}): the loss factor may read high')
        line.m[k], line.m_lo[k], line.m_hi[k] = inv.m, fit.m_lo, fit.m_hi
        line.m_lower_bound[k] = inv.lower_bound
        line.n[k] = inv.m / (eta * fc)
        line.n_lo[k] = fit.m_lo / (fit.eta_hi * fc)
        line.n_hi[k] = fit.m_hi / (fit.eta_lo * fc)
        line.m_route[k] = line.n_route[k] = 'variance'
        if kind == 'point':
            _reim(line, k, s, fit, fc, B, spacing, bands, alpha, tables)
    elif count >= MIN_PEAKS or line.fit_count[k] > 0:
        line.regime[k] = 'separate'
        _from_peaks(line, k, fc, count, lines * B)
        if not apart:          # the peak count or the variance is at or above SEPARATE_M
            line.n_hi[k] = line.m_hi[k] = math.inf
            line.m_lower_bound[k] = True
            notes.insert(0, 'peaks may merge: n is a lower bound')
    else:
        line.regime[k] = 'empty'
        line.eta[k] = line.eta_lo[k] = line.eta_hi[k] = float('nan')
    if why:
        notes.insert(0, why)
    line.reason[k] = '; '.join(([note] if note else []) + notes)


def _estimate_line(line, f, Y, rows, fc, f_lo, f_hi, kind, spacing, bands, alpha, tables,
                   noise_Y2=None, noise_why=None, gated=False):
    """Fill ``line``'s per-band values: statistics, regime, routes 1 to 4, headline values.

    ``noise_Y2`` is the noise floor of ``|Y|^2`` from a time record (None
    without one), ``noise_why`` the gates' reason per band (``_noise_gates``)
    and ``gated`` True when a time record or a usable coherence was there to
    gate with (without one, ``_settle`` reads a band at the top of the tables
    as 'noise').

    Returns the ``BandStats`` of each band, None where the band has fewer than
    ``MIN_BAND_BINS`` finite bins.
    """
    noise_why = noise_why or [''] * len(rows)
    ratio = BAND_RATIOS[bands]
    stats = [None] * len(rows)
    for k, (i0, i1) in enumerate(rows):
        c, B = fc[k], f_hi[k] - f_lo[k]
        finite = int(np.count_nonzero(np.isfinite(Y[i0:i1])))
        if finite >= MIN_BAND_BINS:
            st = stats[k] = band_statistics(f, Y, i0, i1, ratio, kind, noise_Y2=noise_Y2)
            line.n_bins[k] = st.n_bins
            line.r[k], line.s[k], line.Y_dir[k], line.hw_bins[k] = st.r, st.s, st.Y_dir, st.hw_bins
        else:
            line.n_bins[k] = finite
        if line.n_bins[k] < MIN_BAND_BINS:
            line.regime[k], line.reason[k] = 'empty', f'too few bins ({line.n_bins[k]} < {MIN_BAND_BINS})'
            continue
        if noise_why[k]:
            line.regime[k], line.reason[k] = 'noise', noise_why[k]
            continue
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
            line.reason[k] = ('near the resolution limit' if gated else
                              'under-resolved, or noise (no time record or coherence to tell)')
            line.eta[k] = st.w_hz / c
            _from_peaks(line, k, c, count, B)
            continue

        fit = _fit_band(st, c, B, count, kind, spacing, bands, alpha, tables)
        _settle(line, k, fit, st.s, count, c, B, kind, spacing, bands, alpha, tables,
                referenced=gated)
    return stats


def motion_per_newton(unit: str | None) -> tuple[str | None, float]:
    """Read the motion a transfer-function unit gives per newton, and its SI scale.

    The unit must be a motion over ``N``, as pydvma and the web app write
    it, the motion with or without parentheses: ``m`` (displacement),
    ``m/s`` (velocity), ``m/s²``, ``m/s2`` or ``m/s^2`` (acceleration), or
    ``g`` (acceleration, 9.80665 m/s² per g). So ``'m/s/N'``,
    ``'(m/s²)/N'`` and ``'(g)/N'`` are read; spaces are ignored. Any other
    unit, such as ``'V/V'`` or ``'(m/s²)/V'``, is not.

    Returns ``(kind, scale)``: ``kind`` is 'dsp', 'vel' or 'acc', and
    ``scale`` converts the unit to m/N, (m/s)/N or (m/s²)/N. Returns
    ``(None, nan)`` for None or a unit that is not read.

    Args:
        unit: the TF's unit string, or None.
    """
    if not isinstance(unit, str) or not unit.replace(' ', '').endswith('/N'):
        return None, float('nan')
    motion = unit.replace(' ', '')[:-2]
    if motion.startswith('(') and motion.endswith(')'):
        motion = motion[1:-1]
    return _MOTIONS.get(motion, (None, float('nan')))


def looks_like_impulse(force) -> bool:
    """Say whether a force record looks like an impulse test.

    An impulse puts at least ``IMPULSE_ENERGY_SHARE`` of its energy in the
    loudest ``IMPULSE_TOP_FRACTION`` of its samples (at least one sample).
    A noise-excited record's tail is response, not noise, so it cannot be
    the noise gate's time record. Non-finite samples are ignored.

    Returns True for an impulse-like record; False for an empty, all-zero
    or all-non-finite one.

    Args:
        force (array_like): the force record, one value per sample.
    """
    x = np.asarray(force, dtype=float).ravel()
    e = np.sort(x[np.isfinite(x)] ** 2)[::-1]
    total = e.sum()
    if e.size == 0 or not total > 0:
        return False
    return bool(e[:max(1, int(e.size * IMPULSE_TOP_FRACTION))].sum() / total
                >= IMPULSE_ENERGY_SHARE)


def line_mobility(result, line: int):
    """Return the frequency axis and the mobility the estimate of a line used.

    The mobility is calibrated, negated when the line's ``polarity_flipped``
    is set, and NaN where bins were dropped.

    Returns ``(f, Y)``: the frequency axis in Hz and the complex mobility.
    Raises ValueError for a line that is not an index of ``result.lines``
    (``'pooled'`` included) or for a result without its inputs.

    Args:
        result (OverlapResult): an ``OverlapResult`` from ``estimate_overlap``.
        line (int): the line's index in ``result.lines``.
    """
    if result._inputs is None:
        raise ValueError("line_mobility needs a result from estimate_overlap")
    n = len(result.lines)
    if not (isinstance(line, (int, np.integer)) and not isinstance(line, bool)
            and 0 <= line < n):
        raise ValueError(f"line must be an index 0 to {n - 1} of the result's lines, "
                         f"got {line!r}")
    d = result._inputs['lines'][line]
    return np.asarray(d['f']), np.asarray(d['Y'])


def _line_unit(tf, ch):
    """The unit string of the line's TfData column, or None."""
    units = getattr(tf, 'units', None)
    if units is None or isinstance(units, str):
        return units
    try:
        return units[ch]
    except (IndexError, TypeError):
        return None


def _fill_mass(line, unit, lines=None):
    """Set ``M = n/(4*Re<Y>)`` per band with ``n``'s interval, on the SI mobility,
    or ``mass_reason`` when the line cannot give a mass or no band gives one.

    A band with a density ``n`` but no mass says why in its reason:
    ``Re<Y>`` is not positive, or its mass interval is wider than
    ``MASS_MAX_SPREAD`` (``M_hi/M_lo`` above it, ``M_lo`` not positive, or
    an open or unknown end while ``M`` is finite; an unknown, NaN, end is
    named as such), when ``M``, ``M_lo`` and ``M_hi`` are hidden (NaN). A
    'transfer' line flagged ``kind_undecided`` says so in ``mass_reason``,
    with its fraction; ``lines``, the pooled result's lines, gives the
    count of flagged lines instead.
    """
    motion, scale = motion_per_newton(unit)
    if line.kind != 'point':
        if not line.kind_undecided:
            line.mass_reason = 'not a point FRF'
        elif lines is not None:
            flagged = sum(L.kind_undecided for L in lines)
            line.mass_reason = (f'kind undecided in {flagged} of {len(lines)} lines: read as '
                                "transfer; pass frf_kind='point' if they are point FRFs")
        else:
            line.mass_reason = (f'kind undecided ({line.kind_fraction:.2f} of bins have Re Y > 0; '
                                f'a point FRF needs {POINT_FRACTION:g}): read as transfer; pass '
                                "frf_kind='point' if it is a point FRF")
    elif motion is None:
        line.mass_reason = 'set the TF unit in Calibrate to get a mass'
    elif motion != line.measurement_type:
        line.mass_reason = (f'unit says {_MOTION_WORDS[motion]} but measured as '
                            f'{line.measurement_type}')
    else:
        four_re = 4.0 * scale * line.Y_dir.real
        good = four_re > 0
        with np.errstate(divide='ignore', invalid='ignore'):
            line.M = np.where(good, line.n / four_re, np.nan)
            line.M_lo = np.where(good, line.n_lo / four_re, np.nan)
            line.M_hi = np.where(good, line.n_hi / four_re, np.nan)
        has_n = np.isfinite(line.n)
        for k in np.flatnonzero(has_n & ~good):
            note = 'no mass: Re<Y> is not positive'
            line.reason[k] = f'{line.reason[k]}; {note}' if line.reason[k] else note
        had_mass = np.isfinite(line.M)
        with np.errstate(divide='ignore', invalid='ignore'):
            within = ((line.M_lo > 0) & np.isfinite(line.M_hi)
                      & (line.M_hi / line.M_lo <= MASS_MAX_SPREAD))
        for k in np.flatnonzero(had_mass & ~within):
            if np.isnan(line.M_lo[k]) or np.isnan(line.M_hi[k]):
                note = 'mass not shown: its interval has an unknown end'
            else:
                note = (f'mass not shown: its interval {line.M_lo[k]:.2g}–{line.M_hi[k]:.2g} kg '
                        f'is wider than ×{MASS_MAX_SPREAD:g}')
            line.reason[k] = f'{line.reason[k]}; {note}' if line.reason[k] else note
            line.M[k] = line.M_lo[k] = line.M_hi[k] = np.nan
        if not np.isfinite(line.M).any():
            line.mass_reason = (
                f"no band's mass interval is within ×{MASS_MAX_SPREAD:g}" if had_mass.any() else
                'no band has a modal density n' if not has_n.any() else
                'Re<Y> is not positive in any band with a modal density n')


def _fill_decay(line, f, Y, fc, f_lo, f_hi, bands):
    """Fill ``eta_decay`` and ``eta_decay_trusted`` from the band decay of the line's mobility.

    The impulse response is the inverse real FFT of ``Y`` on the one-sided grid
    0 to ``f[-1]`` at the line's spacing, with the 0 Hz bin, the bins below
    ``f[0]`` and every non-finite bin set to zero. Its band reverberation times
    come from ``analysis.calculate_damping_by_band``; each overlap band takes
    the decay band nearest in log frequency within a sixth of an octave, and
    ``eta = T60_ETA/(fc*T60)``, trusted when that band's T20 or T30 flag is
    empty. A record the decay cannot read (``ValueError``) leaves the line NaN.
    """
    df = float(f[1] - f[0])
    idx = np.rint(np.asarray(f) / df).astype(int)
    spec = np.zeros(int(idx[-1]) + 1, dtype=complex)
    good = np.isfinite(Y) & (idx > 0)
    spec[idx[good]] = Y[good]
    h = np.fft.irfft(spec)
    td = TimeData(np.arange(h.size) / (2 * f[-1]), h[:, None],
                  MySettings(fs=2 * f[-1], channels=1))
    try:
        out = calculate_damping_by_band(td, n_chan=0, bands=bands,
                                        f_range=(f_lo[0], f_hi[-1]))
    except ValueError:
        return
    dfc, T60 = np.asarray(out['fc'], dtype=float), np.asarray(out['T60'], dtype=float)
    if dfc.size == 0:
        return
    for k, c in enumerate(fc):
        j = int(np.argmin(np.abs(np.log2(dfc / c))))
        if abs(math.log2(dfc[j] / c)) <= 1 / 6 and np.isfinite(T60[j]) and T60[j] > 0:
            line.eta_decay[k] = T60_ETA / (c * T60[j])
            line.eta_decay_trusted[k] = not (out['T20_flag'][j] and out['T30_flag'][j])


def _majority(regimes):
    """The most common of ``regimes``, ties broken in ``REGIMES`` order, and its count.
    An 'undecided' regime counts as 'statistical' (both carry a variance ``m``), so the
    result is never 'undecided'."""
    regimes = ['statistical' if g == 'undecided' else g for g in regimes]
    best = max(REGIMES, key=regimes.count)       # max keeps the first of equal counts
    return best, regimes.count(best)


def _nanmedian(x):
    """The median of the finite values of ``x``; NaN, without a warning, when there are none."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    return float(np.median(x)) if x.size else float('nan')


def _nanaverage(values, weights):
    """The weighted mean over axis 0 of ``values`` (real or complex), skipping NaN
    entries with their weights; NaN where every entry is NaN."""
    v = np.asarray(values)
    w = np.broadcast_to(np.asarray(weights, dtype=float).reshape((-1,) + (1,) * (v.ndim - 1)),
                        v.shape)
    ok = ~np.isnan(v)
    total = np.sum(np.where(ok, w, 0.0), axis=0)
    with np.errstate(divide='ignore', invalid='ignore'):
        out = np.sum(np.where(ok, v * w, 0), axis=0) / total
    return np.where(total > 0, out, np.nan)


def _pooled_rho(stats, weights):
    """The mean autocorrelation of ``stats`` weighted by ``weights``, over the lags every
    line has, and the Lorentzian refitted to it as ``band_statistics`` fits one line's:
    from the first lag below one half, with the amplitude threshold of the pooled bins,
    ``3/sqrt(sum(weights))``. Returns ``(lags_hz, rho, w_hz, a)``."""
    nan = float('nan')
    L = min(st.lags_hz.size for st in stats)
    lags = stats[0].lags_hz[:L]
    if not L:
        return lags, np.zeros(0), nan, nan
    rho = _nanaverage([st.rho[:L] for st in stats], weights)
    below = np.flatnonzero(rho < _RHO_HALF)
    k0 = int(below[0]) + 1 if below.size else L
    min_amp = max(_MIN_FIT_AMP, _RHO_AMP_SIGMAS / math.sqrt(np.sum(weights)))
    w_hz, a = _fit_width(lags, rho, k0 * lags[0], min_amp)
    return lags, rho, w_hz, a


def _mean_stats(stats):
    """``BandStats`` of one band pooled over lines on one frequency axis.

    ``r`` and ``s`` are the medians over the lines: the tables' curves are
    medians, and the median of N lines estimates the median curve, where
    the mean of a heavy-tailed ``r`` (a transfer FRF's is) lies above it and
    would read ``m`` low. ``Y_dir``, ``y2_mean`` and ``rho`` are means
    weighted by the lines' bin counts, and the width is refitted to the mean
    ``rho`` (``_pooled_rho``). Every median and mean skips a line's NaN
    value, so one NaN line does not blank the pool. ``n_bins`` is the lines'
    total; ``peaks`` is empty.
    """
    nan = float('nan')
    weights = np.array([st.n_bins for st in stats], dtype=float)
    lags, rho, w_hz, a = _pooled_rho(stats, weights)
    hw_bins = w_hz / lags[0] if lags.size else nan
    rho_fit = _lorentzian(lags, a, w_hz) if np.isfinite(w_hz) else np.full(lags.size, nan)
    return BandStats(int(weights.sum()), _nanmedian([st.r for st in stats]),
                     _nanmedian([st.s for st in stats]), float(w_hz), float(hw_bins), lags,
                     rho, rho_fit, complex(_nanaverage([st.Y_dir for st in stats], weights)),
                     float(_nanaverage([st.y2_mean for st in stats], weights)),
                     np.zeros(0, dtype=int), float(a))


def _median_read(stat, R, kind, spacing, bands, alpha, tables):
    """A median of ``r`` over lines read off the median curve of the ``r`` table at ``R``.

    The curve is read as ``invert_m`` reads it (``_curves``). ``m`` is where
    it meets ``stat``, and ``lo = m = hi``: the interval comes from the
    bootstrap over the lines. At or below the curve at the largest m (its
    flat part) ``m`` is a lower bound: ``lower_bound`` is True, ``m = lo``
    is the largest m and ``hi`` is inf. ``in_domain`` as ``invert_m``'s.
    Returns an ``MInversion``, all NaN when ``stat`` or ``R`` is NaN or the
    curve has fewer than two finite m.
    """
    nan = float('nan')
    q50 = _curves(tables, kind, spacing, bands, alpha, R)[1]
    keep = np.isfinite(q50)
    if math.isnan(stat) or keep.sum() < 2:
        return MInversion(nan, nan, nan, False, False)
    mg, q50 = _float_array(tables['m_grid'])[keep], q50[keep]
    Rg = tables['R_grid']
    in_domain = bool(Rg[0] <= R <= Rg[-1]) and not stat > q50[0]
    if stat <= q50[-1]:
        return MInversion(float(mg[-1]), float(mg[-1]), math.inf, True, in_domain)
    m = _solve(mg, q50, stat)
    return MInversion(m, m, m, False, in_domain)


def _percentile(x, q):
    """The ``q``-th percentile of ``x`` by linear interpolation, ``x`` possibly holding inf;
    inf when the interpolation reaches an inf."""
    x = np.sort(x)
    pos = q / 100 * (x.size - 1)
    i = int(math.floor(pos))
    t = pos - i
    if t == 0:
        return float(x[i])
    if math.isinf(x[i + 1]):
        return math.inf
    return float(x[i] + (x[i + 1] - x[i]) * t)


def _bootstrap_m(stats, R, kind, spacing, bands, alpha, tables):
    """16th and 84th percentiles of the pooled overlap over ``BOOTSTRAP_DRAWS`` line resamplings.

    Each draw takes the lines with replacement (``default_rng(0)``) and
    reads the median of their ``r`` off the median curve at the pooled
    ``R`` (``_median_read``); a draw on the curve's flat part counts as
    inf. The width, and so ``eta`` and ``R``, are held: refitting the width
    and solving ``eta`` again in every draw cost about 3 s more on eight
    lines, and held the truth about as often.
    Returns ``(nan, nan)`` when no draw reads.
    """
    nan = float('nan')
    rng = np.random.default_rng(0)
    r = np.array([st.r for st in stats])
    draws = np.full(BOOTSTRAP_DRAWS, nan)
    for d in range(BOOTSTRAP_DRAWS):
        counts = np.bincount(rng.integers(0, r.size, r.size), minlength=r.size)
        inv = _median_read(_nanmedian(np.repeat(r, counts)), R, kind, spacing, bands, alpha,
                           tables)
        draws[d] = math.inf if inv.lower_bound else inv.m
    draws = draws[~np.isnan(draws)]
    if not draws.size:
        return nan, nan
    return _percentile(draws, 16), _percentile(draws, 84)


def _pooled_fit(fit, lo, hi, m_max):
    """``fit`` with the bootstrap's interval ``(lo, hi)`` around its median reading.

    ``hi`` inf makes ``m`` a lower bound. A reading on the flat part is a
    lower bound with ``m = lo`` (the largest m, ``m_max``, when ``lo`` is
    inf too). The interval is widened to hold ``m``.
    """
    inv = fit.inv
    if inv.lower_bound:
        m = lo if math.isfinite(lo) else m_max
    else:
        m = inv.m
    lower_bound = inv.lower_bound or math.isinf(hi)
    m_lo, m_hi = min(lo, m), max(hi, m)
    return replace(fit, inv=MInversion(m, m_lo, m_hi, lower_bound, inv.in_domain),
                   m_lo=m_lo, m_hi=m_hi)


def _pool(lines, line_stats, gates, fc, f_lo, f_hi, spacing, bands, alpha, tables):
    """The pooled ``LineResult`` of ``lines`` (one kind, one axis), its ``BandStats`` per
    band (None where no line has statistics outside the bands the noise gates marked
    'noise'), and per band whether the variance route's pooled ``m`` is a lower bound.

    ``gates`` holds, per line, ``(referenced, why)``: whether the line had a noise
    reference (a time record or a usable coherence) and the gates' reason per band
    (``_noise_gates``). A band the gates marked 'noise' leaves its line out of the
    pooled statistics; a band rule 6 read as 'noise' (at the top of the tables with no
    reference) keeps it, as its statistics are sound and only their reading is in doubt.
    The pooled band has a reference when any line that entered it had one.
    """
    nan = float('nan')
    kind = lines[0].kind
    types = {line.measurement_type for line in lines}
    pool = _blank_line(fc.size, label='pooled', kind=kind, kind_fraction=nan,
                       polarity_flipped=False, suggested_type=None,
                       measurement_type=types.pop() if len(types) == 1 else '')
    pool.kind_undecided = any(line.kind_undecided for line in lines)
    pooled_stats = [None] * fc.size
    lower_bound = [False] * fc.size
    for k in range(fc.size):
        c, B = fc[k], f_hi[k] - f_lo[k]
        regime, votes = _majority([line.regime[k] for line in lines])
        undecided = regime == 'statistical' and any(line.regime[k] == 'undecided'
                                                    for line in lines)
        note = (f'{votes} of {len(lines)} lines are '
                + ('statistical or undecided' if undecided else regime))
        members = [i for i, line in enumerate(lines) if line_stats[i][k] is not None
                   and line.n_bins[k] >= MIN_BAND_BINS and not gates[i][1][k]]
        st = None
        if members:
            st = pooled_stats[k] = _mean_stats([line_stats[i][k] for i in members])
            pool.n_bins[k], pool.r[k], pool.s[k] = st.n_bins, st.r, st.s
            pool.Y_dir[k], pool.hw_bins[k] = st.Y_dir, st.hw_bins
        counted = [lines[i] for i in members if np.isfinite(lines[i].peak_count[k])]
        count = sum(line.peak_count[k] for line in counted)
        if counted:
            pool.peak_count[k], pool.n_peaks[k] = count, count / (len(counted) * B)
            fitted = np.array([line.fit_count[k] for line in counted])
            if np.isfinite(fitted).all():          # the fit spans the band
                pool.fit_count[k], pool.n_fit[k] = fitted.sum(), fitted.sum() / (len(counted) * B)
                etas = [line.eta_fit[k] for line in counted if np.isfinite(line.eta_fit[k])]
                pool.eta_fit[k] = np.mean(etas) if etas else nan
        if regime in ('statistical', 'separate') and st is not None and np.isfinite(st.w_hz):
            several, n_count = len(members) >= 3, count / len(counted)

            def median_read(R, r=st.r):
                return _median_read(r, R, kind, spacing, bands, alpha, tables)

            fit = _fit_band(st, c, B, n_count, kind, spacing, bands, alpha, tables,
                            invert=median_read if several else None)
            if several and fit.informative:
                lo, hi = _bootstrap_m([line_stats[i][k] for i in members], fit.R, kind, spacing,
                                      bands, alpha, tables)
                if not math.isnan(lo):
                    fit = _pooled_fit(fit, lo, hi, float(tables['m_grid'][-1]))
            lower_bound[k] = bool(fit.informative and fit.inv.lower_bound)
            _settle(pool, k, fit, st.s, count, c, B, kind, spacing, bands, alpha, tables,
                    referenced=any(gates[i][0] for i in members), lines=len(counted),
                    statistical=regime == 'statistical', note=note, pooled=True)
        elif regime in ('statistical', 'separate'):
            pool.regime[k] = 'empty'
            pool.reason[k] = f'{note}; no measurable correlation width in the mean over the lines'
        else:
            reasons = [line.reason[k] for line in lines if line.regime[k] == regime]
            pool.regime[k] = regime
            pool.reason[k] = '; '.join(filter(None, (note, max(reasons, key=reasons.count))))
            if regime == 'under-resolved' and st is not None:
                pool.eta[k] = st.w_hz / c
                if counted:
                    _from_peaks(pool, k, c, count, len(counted) * B)
    for k in range(fc.size):
        trusted = [line.eta_decay[k] for line in lines if line.eta_decay_trusted[k]]
        if trusted:
            pool.eta_decay[k], pool.eta_decay_trusted[k] = float(np.median(trusted)), True
    return pool, pooled_stats, lower_bound


def estimate_overlap(tf_data, channel=0, *, measurement_type='acc', frf_kind='auto',
                     bands='third-octave', f_range=None, spacing='wl', alpha=3.0,
                     band_decay=False, pooled=False, modal_data=None, modal_channel=None,
                     time_data=None, fallback_type='acc') -> OverlapResult:
    """Estimate loss factor, modal overlap and modal density band by band.

    Each line's FRF column is multiplied by its ``channel_cal_factors``
    entry, as displayed, and converted to mobility (``to_mobility``). A run
    of at least ``CONSTANT_RUN_BINS`` consecutive identical values in the
    column is a fill (a placeholder written past the end of a measurement,
    for example), not data: its bins, and the coherence there, are NaN
    before anything below, and each band that loses bins to it says how
    many in its reason ("constant values (a fill), not data"). The
    noise gates (rule 2 below) run first, since neither depends on the kind.
    The kind is then decided on the finite bins of the band range outside
    the bands the gates mark 'noise' (all of the band range when no band,
    or every band, is): a point FRF has ``Re Y > 0`` on at least
    ``POINT_FRACTION`` of them; one with ``Re Y > 0`` on at most
    ``1 - POINT_FRACTION`` is a point FRF of reversed polarity and is
    negated. With ``frf_kind='auto'``, a line classed 'transfer' whose
    fraction is at least ``KIND_UNDECIDED_FRACTION``, or at most
    ``1 - KIND_UNDECIDED_FRACTION``, is flagged ``kind_undecided``: it is
    still read as transfer (transfer tables, no route 3, no mass), and its
    ``mass_reason`` gives the fraction and says to pass ``frf_kind='point'``
    if it is a point FRF. The 'auto' type is
    suggested from the same bins (``fallback_type`` when they suggest none,
    as for a transfer FRF): the gates first run with the type the whole
    band range suggests, and run again when the bins outside 'noise' bands
    suggest another. Non-finite bins are dropped from every statistic.

    The bands are the IEC ladder ``bands`` inside ``f_range``. Each band's
    statistics come from ``_overlap_stats.band_statistics`` and its regime
    from the first rule that holds:

    1. fewer than ``MIN_BAND_BINS`` bins: 'empty';
    2. 'noise', when either gate trips. With a time record: ``snr_db``,
       the band mean of the sliding mean ``P`` of ``|Y|^2`` over the band
       mean of the same sliding mean of the noise floor, both over the rows
       the statistics keep (``band_snr``), in dB, is under
       ``NOISE_MARGIN_DB``. The noise floor is the DFT power of the
       response's last ``DECAY_TAIL_FRACTION`` of the record with its
       linear trend removed (a DC offset or a settling drift is not noise),
       scaled to the whole record's DFT, over the force's ``|F|^2``, read
       at the record's DFT bin nearest each line bin and converted to
       mobility like ``Y``;
       a counted peak then also needs a prominence of three times the
       floor's rms ``|Y|``. With a coherence that is not at least 0.999
       everywhere (one frame's coherence is 1 and is ignored): the band
       median is below ``COHERENCE_MIN``;
    3. no measurable correlation width: 'empty';
    4. fewer than ``MIN_PEAKS`` peaks and no fitted modes in the band: 'empty'
       (fitted modes let the band go on to the next steps);
    5. raw correlation half-width ``w`` under ``UNDER_RESOLVED_BINS`` bins:
       'under-resolved' (``eta = w/f_c``, uncorrected and with no interval;
       ``n`` from the peak count, or from the fitted count with fewer than
       ``MIN_PEAKS`` peaks). At small R the raw width under-reads the true
       one (about 0.35 at R of about 10), so a heavily damped band (R below
       about 20) needs roughly 9 or more bins per half-power width to pass;
       correcting the width first would admit unresolved bands, whose
       coarse grid inflates the raw width, with ``eta`` several times too
       high. Without a time record or a usable coherence the reason says
       the band may be noise instead;
    6. otherwise ``eta`` is corrected for the width's bias: it is the root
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
       tables, ``m`` is not below them and ``m*R >= MIN_EXPECTED_MODES``,
       except that such a band is 'noise' when the line has no time record
       and no usable coherence and ``m`` is a lower bound at the top of the
       tables (the largest tabulated m, 30): noise, a smooth stretch with no
       modes and a high overlap all read there (a transfer FRF's statistic
       gets there by m of about 3 at R = 10), and nothing tells them apart
       (reason "noise, no modes, or a high overlap: m reads at the top of
       the tables (30) and there is no time record or coherence to tell");
       and 'undecided' when its ``m_lo`` is below ``SEPARATE_M``, since the
       peaks may then be separate (reason "undecided: the overlap's interval
       reaches below 0.5 (m ..., 16–84 % ...–...), so the peaks may be
       separate"); else 'separate' with the
       peak count as a lower bound (the peaks may merge), or 'empty' with
       fewer than ``MIN_PEAKS`` peaks and no fitted modes in the band, with
       the reason.

    Headline values: a 'statistical' or 'undecided' band takes ``m`` from
    the variance route and ``n = m/(eta*f_c)``, with
    ``n_lo = m_lo/(eta_hi*f_c)`` and ``n_hi = m_hi/(eta_lo*f_c)``; a
    lower-bound ``m`` sets ``m_lower_bound`` and makes ``n_hi`` inf. A
    'separate' or 'under-resolved' band takes
    ``n = count/B`` from the peak count (the fitted count, route 'fit', when there are fewer than ``MIN_PEAKS`` peaks and fitted modes in the band), with the interval
    ``count -/+ sqrt(count)``, and ``m = n*eta*f_c``, whose interval
    multiplies the ends of the intervals of ``n`` and ``eta``; when it is
    a lower bound, ``n_hi`` and ``m_hi`` are inf and ``m_lower_bound`` is
    set. An 'empty' or 'noise' band has no headline values (``eta``, ``m``,
    ``n`` and their intervals NaN, no mass, ``m_route`` and ``n_route``
    ''). A band that rule 6 read as 'noise' or 'empty' keeps the variance
    route's ``m_var``, ``m_var_lo``, ``m_var_hi`` and ``n_var``, so the
    reading can still be shown.

    Every band has a reason. A 'statistical' or 'undecided' band's says
    which statistic set ``m`` ("m from the variance of Re Y" for a point
    FRF, "of |Y|^2" for a transfer FRF) and, when ``m`` is a lower bound,
    that it is one; an 'undecided' band's then gives ``m`` and its interval.
    When its raw half-width ``hw_bins`` is under ``HW_GEN`` (6) bins, the
    resolution the calibration tables were made at, the band keeps its
    values and the reason adds that it is near the resolution limit and the
    loss factor may read high: such a band passed the raw gate of rule 5
    because its raw width read high, and the table correction multiplies it
    (on synthetic point FRFs at m = 3, R = 30 and 6 bins per half-power
    width, the 'statistical' bands read ``eta`` 1.5 times the truth). A
    band whose raw width read higher still, at or above ``HW_GEN`` bins,
    is not flagged: it cannot be told from a resolved band.

    Route 3 runs on the 'statistical' and 'undecided' bands of a point FRF: ``m_reim`` reads
    the Re+Im statistic ``s`` off its own table columns at the same three
    ``R`` values as the variance route, with the same interval rule (none
    when the statistic fits every tabulated overlap), and
    ``n_reim = m_reim/(eta*f_c)``.

    The mass ``M = n/(4*Re<Y>)`` (Woodhouse & Langley 2012, Eq 10, n per
    Hz) uses the headline ``n``, ``Re<Y>`` the band mean of the sliding
    direct field in SI units (the calibration factor times the unit's
    scale, ``motion_per_newton``); ``M_lo`` and ``M_hi`` come from ``n_lo``
    and ``n_hi``, and a band without ``n`` has no mass. It needs a point
    FRF whose TF unit is a motion per newton that matches the
    measured-as type in use; otherwise ``mass_reason`` says why (for a
    ``kind_undecided`` line, "kind undecided (<fraction> of bins have Re Y
    > 0; a point FRF needs 0.9): read as transfer; pass frf_kind='point' if
    it is a point FRF"), as it does when no band gives a mass. A band with
    ``n`` whose ``Re<Y>`` is not positive has no mass, and its reason says
    so. A band whose mass interval is wider than ``MASS_MAX_SPREAD``
    (``M_hi/M_lo`` above it, or an end that is 0, infinite or unknown)
    has its mass hidden: ``M``, ``M_lo`` and ``M_hi`` are NaN and its
    reason says "mass not shown: its interval <lo>–<hi> kg is wider than
    ×4", or "mass not shown: its interval has an unknown end" when an end
    is NaN (as a NaN ``eta_lo`` or ``eta_hi`` leaves it); when that leaves
    no band with a mass, ``mass_reason`` is "no band's mass interval is
    within ×4". Since ``n``'s interval compounds those of ``m`` and
    ``eta``, few 'statistical' bands at small R pass.

    Several lines are each estimated as above. With ``pooled`` they are also
    pooled into ``OverlapResult.pooled``, a ``LineResult`` labelled
    'pooled'. In each band:

    - the lines that enter are those with statistics (at least
      ``MIN_BAND_BINS`` bins) outside the bands the gates (rule 2) mark
      'noise'; a band rule 6 read as 'noise' at the top of the tables
      enters, as its statistics are sound and only their reading is in
      doubt. Their ``r`` and ``s`` are
      the medians over the lines: the tables' curves are medians of one
      line's statistic, and the median of N lines estimates that median,
      while the mean of a heavy-tailed ``r`` (a transfer FRF's) lies above
      it and would read ``m`` low. Their ``Y_dir`` and correlation ``rho``
      are averaged, weighted by bin count (``rho`` over the lags every line
      has), and the width ``w`` is refitted to the mean ``rho``.
      ``n_bins`` is their total;
      ``peak_count`` and ``fit_count`` are totals over the lines whose
      peaks were counted, ``n_peaks`` and ``n_fit`` divide those by the
      lines' bands together, and ``eta_fit`` is their mean;
    - the regime is the lines' most common one, a line's 'undecided'
      counting as 'statistical' (both carry a variance ``m``), ties broken
      in ``REGIMES`` order, and the reason starts "k of N lines are
      <regime>" ("k of N lines are statistical or undecided" when an
      'undecided' line was counted; then, for an 'empty', 'noise' or
      'under-resolved' band, those lines' commonest reason, and for a
      'statistical' or 'undecided' one "m from the median over the lines of
      the variance of ..."). A pooled
      'statistical' or 'separate' band solves rule 6 on the pooled
      statistics: ``eta`` is the fixed point with the pooled ``w``, and
      ``m`` the inversion of the median ``r`` at ``R(eta)``. A pooled ``m``
      needs the majority
      'statistical' and passes the same checks as one line's (``R`` in the
      tables, ``m`` not below them, ``m*R >= MIN_EXPECTED_MODES``); it is
      then 'statistical', or 'undecided' by the same rule on the pooled
      interval, or 'noise' when it reads at the top of the tables and no
      line that entered the band had a time record or a usable coherence.
      Failing the checks, or with a 'separate' majority, the band is
      'separate' (or 'empty') as for one line, with ``n`` from the peaks of all the lines,
      ``sum(count)/(n_lines*B)``, and the interval
      ``(sum(count) -/+ sqrt(sum(count)))/(n_lines*B)``, ``n_lines`` the
      lines whose peaks were counted (the fitted count when the peaks are
      fewer than ``MIN_PEAKS``, as for one line);
    - with at least 3 lines in the band, the median ``r`` is read off the
      table's median curve alone (as ``invert_m`` reads it), both in the
      fixed point and for ``m``; the 16th and 84th percentile curves
      describe one line's spread, not a median's. The variance route's
      interval (``m_lo``, ``m_hi``, and so ``n_lo``, ``n_hi``) is the 16th
      to 84th percentile over ``BOOTSTRAP_DRAWS`` resamplings of those
      lines with replacement (``default_rng(0)`` in each band), each
      reading its median ``r`` off the median curve at the pooled ``R``; a
      draw on the curve's flat part (at or below its value at the largest
      m) counts as inf. An inf 84th percentile makes ``m_hi`` inf and ``m``
      a lower bound; a pooled median on the flat part makes ``m`` a lower
      bound equal to the 16th percentile (the largest tabulated m when that
      is inf too). The interval is widened to hold ``m``. ``w``, and so
      ``eta`` and ``R``, are held at their pooled values in the draws
      (refitting the width and solving ``eta`` in every draw cost about 3 s
      more on eight lines, and held the truth about as often). So the
      pooled ``eta_lo`` and ``eta_hi`` are the table interval of the pooled
      fit (rule 6 with the 84th and 16th width-bias percentiles), and the
      pooled ``m`` interval leaves out ``eta``'s uncertainty: it is the
      spread over the lines alone. With fewer than 3 lines the median ``r``
      is inverted as one line's (``invert_m``), with the tables' interval;
      so is route 3's ``m_reim`` from the median ``s``;
    - an 'under-resolved' majority gives the raw ``eta = w/f_c`` with no
      interval, and ``n`` and ``m = n*eta*f_c`` from the peaks of the lines
      as a 'separate' majority does (``m_lo``, ``m_hi`` NaN, as ``eta`` has
      no interval); an 'empty' or 'noise' majority gives no headline
      values;
    - the mass uses the pooled ``n`` and ``Y_dir`` when the lines share one
      TF unit and one measured-as type, with the same ``MASS_MAX_SPREAD``
      rule. ``kind_undecided`` is True when any line's is (``mass_reason``
      then counts those lines). The per-line fields
      (``kind_fraction``, ``suggested_type``, ``snr_db``, ``eta_decay``,
      the ``alpha_fit`` diagnostic) are NaN, None or False, and
      ``measurement_type`` is '' when the lines' types differ.

    ``evidence`` returns the arrays behind any band of a line or of the
    pooled result.

    Returns an ``OverlapResult``.

    Args:
        tf_data (TfData or list): a TfData, one ``(TfData, channel)`` tuple, or a list of ``(TfData, channel)`` lines (a bare TfData in the list takes ``channel``).
        channel (int): the TfData column, when ``tf_data`` is one TfData; a column of it, from 0.
        measurement_type (str): what the FRF measures, 'acc', 'vel' or 'dsp'; 'auto' takes the type a point FRF suggests (``suggest_measurement_type``) on the bins outside 'noise' bands, else ``fallback_type`` (a transfer FRF suggests none, and with ``frf_kind='transfer'`` no suggestion is taken).
        fallback_type (str): the type 'auto' resolves to when the FRF suggests none, 'acc', 'vel' or 'dsp' (the app passes its Fit card's setting); unused unless ``measurement_type`` is 'auto'.
        frf_kind (str): 'auto' to detect point or transfer, or 'point' or 'transfer' to force it; only 'auto' flags a line ``kind_undecided``.
        bands (str): 'octave' or 'third-octave'.
        f_range (tuple or None): ``(f_lo, f_hi)`` in Hz, ``f_lo < f_hi``, holding at least one whole band, or None for the default: from the lower edge of the lowest band of the ``bands`` ladder that holds at least ``MIN_BAND_BINS`` bins (from the first positive bin when none does) up to ``0.45*fs``, fs = 2*f[-1]; with several lines, the bins are counted on the finest line's axis (the smallest step) and the top is the largest of the lines' ``0.45*fs``. The per-band gates then judge each band's resolution, so the lowest bands of the default range often read 'empty' or 'under-resolved'.
        spacing (str): natural-frequency spacing model of the tables, one of 'wl', 'random' or 'even'.
        alpha (float): kurtosis of the mode shapes; 3 for Gaussian shapes. It must be finite and above 1 for 'wl' and 'even' spacing (above 0 for 'random'), where the tables' rescaling ``alpha_scale`` is positive.
        band_decay (bool): True to also fill ``eta_decay`` and ``eta_decay_trusted`` from the band decay of each line's impulse response (``analysis.calculate_damping_by_band``), a cross-check on the other routes; with ``pooled`` the pooled value in a band is the median of the lines' trusted values there.
        pooled (bool): True to also pool the lines into ``OverlapResult.pooled``; they must be of one kind and on one frequency axis.
        modal_data (ModalData or None): a ModalData fitted to the same structure, or None. It is a reference only and never changes the headline values: ``n_fit``, ``eta_fit`` and ``fit_count`` are filled in the bands it spans (``f_lo`` at least its lowest ``fn`` and ``f_hi`` at most its highest), whatever their regime; fitted modes in a band stop it being 'empty' for too few peaks; and ``alpha_fit`` with its interval reports the mode-shape kurtosis the fit suggests, which is never used in place of ``alpha``.
        modal_channel (int, list or None): the fit's channel to read, or None for each line's own ``channel``; or a list or tuple aligned with the lines, each entry an int (that line's column of the fit) or None (the fit does not cover that line: no fitted modes for it).
        time_data (TimeData, list or None): the time record the TF was computed from: a TimeData for every line, a list of TimeData (or None) aligned with the lines, or None for no noise gate from a time record. Pass it only for an impulse test (see ``looks_like_impulse``) whose TF is one frame over the whole record: the noise floor is taken from the response's last DECAY_TAIL_FRACTION of the record, which is noise only after an impulse has decayed (a noise-excited record's tail is response), and it is scaled to the whole record's DFT, which a TF averaged over frames is not. The tail's linear trend (offset and slope) is removed first, so a DC-coupled channel's offset or a settling drift does not count as noise.

    Raises:
        ValueError: an unknown ``measurement_type``, ``fallback_type``,
            ``frf_kind``, ``bands`` or ``spacing``; an ``alpha`` the
            tables cannot be rescaled to (not finite, or at most 1 for
            'wl' or 'even' spacing, at most 0 for 'random'); an
            ``f_range`` that is not two finite frequencies with
            ``f_lo < f_hi``, or a given or default ``f_range`` that holds
            no whole band; a channel that is not a column of its TfData; a
            line whose frequency axis is not uniform; a coherence whose
            length is not the line's number of bins, or without the
            line's column; a ``time_data`` list whose length is not the
            number of lines, a time record with fewer than two samples,
            or one without the line's response or force column; or
            ``pooled`` with lines of more than one kind ("pooled needs
            lines of one kind: ...") or on different frequency axes
            ("pooled needs one frequency axis: <label> differs").
        TypeError: a ``tf_data`` item that is not a TfData or a
            ``(TfData, channel)`` pair, a channel that is not an integer,
            or a ``time_data`` record that is not a TimeData or None.
        RuntimeError: the calibration tables are for another estimator version.
    """
    for name, value, known in (('measurement_type', measurement_type, _TYPES + ('auto',)),
                               ('fallback_type', fallback_type, _TYPES),
                               ('frf_kind', frf_kind, _FRF_KINDS),
                               ('bands', bands, tuple(BAND_RATIOS)),
                               ('spacing', spacing, SPACINGS)):
        if value not in known:
            raise ValueError(f"{name} must be one of {known}, got {value!r}")
    if not (math.isfinite(alpha) and alpha_scale(alpha, spacing) > 0):
        floor = 0 if spacing == 'random' else 1
        raise ValueError(f"alpha must be a finite kurtosis above {floor} for spacing {spacing!r}, "
                         f"got {alpha!r}")
    if f_range is not None:
        given = (float(f_range[0]), float(f_range[1]))
        if not (math.isfinite(given[0]) and math.isfinite(given[1]) and given[0] < given[1]):
            raise ValueError(f"f_range must be (f_lo, f_hi) in Hz with f_lo < f_hi, got "
                             f"{tuple(f_range)}")
    tables = load_tables()

    specs = _line_specs(tf_data, channel)
    records = time_data if isinstance(time_data, (list, tuple)) else [time_data] * len(specs)
    if len(records) != len(specs):
        raise ValueError(f"time_data has {len(records)} records for {len(specs)} lines")
    for i, td in enumerate(records):
        if td is not None and not isinstance(td, TimeData):
            raise TypeError(f"time_data must be a TimeData, a list of TimeData (or None), or "
                            f"None; record {i} is {type(td).__name__}")
        if td is not None and np.shape(td.time_data)[0] < 2:
            raise ValueError(f"time_data record {i} has {np.shape(td.time_data)[0]} samples; the "
                             "noise floor needs the whole impulse record")
    data = [(label, *_axis_and_frf(tf, ch, label)) for tf, ch, label in specs]
    if pooled:
        for label, f, _, _ in data[1:]:
            if not np.array_equal(f, data[0][1]):
                raise ValueError(f"pooled needs one frequency axis: {label!r} differs")
    default = f_range is None
    if default:
        f_range = _default_range([f for _, f, _, _ in data], bands)
    f_range = (float(f_range[0]), float(f_range[1]))
    tab = acoustics.band_table(bands, *f_range)
    fc, f_lo, f_hi = (np.array(tab[key], dtype=float) for key in ('centre', 'lower', 'upper'))
    if not fc.size:
        raise ValueError(f"{'the default f_range' if default else 'f_range'} "
                         f"({f_range[0]:g}, {f_range[1]:g}) Hz holds no whole {bands} band"
                         + ("; the frequency axis is too short" if default else "; widen it"))
    span = (f_lo[0], f_hi[-1])

    ratio = BAND_RATIOS[bands]
    per_line_fit = isinstance(modal_channel, (list, tuple))
    if per_line_fit and len(modal_channel) != len(specs):
        raise ValueError(f"modal_channel has {len(modal_channel)} entries for {len(specs)} lines")
    lines, inputs, line_stats, gates = [], [], [], []
    for i, ((tf, ch, _), (label, f, df, H), td) in enumerate(zip(specs, data, records)):
        sel = (f >= span[0]) & (f < span[1])
        rows = [(int(np.searchsorted(f, lo, side='left')), int(np.searchsorted(f, hi, side='left')))
                for lo, hi in zip(f_lo, f_hi)]
        fill = _fill_mask(H)
        coherence = _usable_coherence(tf, ch, f.size, label)
        if fill.any():                  # a placeholder, not data: NaN before every vote
            H = np.where(fill, complex(np.nan, np.nan), H)
            if coherence is not None:
                coherence = np.where(fill, np.nan, coherence)

        def gate(mt):
            """Mobility for ``mt``, its noise floor, the gates, and the bins with signal."""
            Y = to_mobility(f, H, mt)
            noise_Y2 = None if td is None else _noise_y2(tf, ch, td, f, mt, label)
            snr, why = _noise_gates(f, Y, noise_Y2, coherence, rows, ratio)
            return Y, noise_Y2, snr, why, _signal_bins(sel, rows, why)

        mt = measurement_type
        if mt == 'auto':
            mt = _resolve_type(suggest_measurement_type(H[sel]), frf_kind, fallback_type)
        Y, noise_Y2, snr, why, use = gate(mt)
        suggested = suggest_measurement_type(H[use])
        if measurement_type == 'auto' and _resolve_type(suggested, frf_kind, fallback_type) != mt:
            mt = _resolve_type(suggested, frf_kind, fallback_type)   # the bins with signal suggest another
            Y, noise_Y2, snr, why, use = gate(mt)
        found, fraction = detect_kind(Y[use])
        kind = {'auto': found, 'transfer': 'transfer',
                'point': 'point-reversed' if found == 'point-reversed' else 'point'}[frf_kind]
        flipped = kind == 'point-reversed'
        if flipped:
            Y, kind = -Y, 'point'
        line = _blank_line(fc.size, label=label, kind=kind, kind_fraction=fraction,
                           polarity_flipped=flipped, measurement_type=mt,
                           suggested_type=suggested)
        # leaning to a point FRF (or a reversed one) without reaching POINT_FRACTION
        line.kind_undecided = bool(frf_kind == 'auto' and kind == 'transfer' and (
            fraction >= KIND_UNDECIDED_FRACTION or fraction <= 1 - KIND_UNDECIDED_FRACTION))
        line.snr_db = snr
        fit_fn = np.zeros(0)
        mc = modal_channel[i] if per_line_fit else modal_channel
        if modal_data is not None and not (per_line_fit and mc is None):
            fit = _fit_modes(modal_data, ch if mc is None else int(mc))
            _fill_fit(line, fit, f_lo, f_hi)
            _fill_alpha(line, fit)
            fit_fn = fit[0]
        referenced = noise_Y2 is not None or coherence is not None
        stats = _estimate_line(line, f, Y, rows, fc, f_lo, f_hi, kind, spacing, bands, alpha,
                               tables, noise_Y2=noise_Y2, noise_why=why, gated=referenced)
        gates.append((referenced, why))
        _note_fill(line, rows, fill)
        _fill_mass(line, _line_unit(tf, ch))
        if band_decay and fc.size:
            _fill_decay(line, f, Y, fc, f_lo, f_hi, bands)
        lines.append(line)
        line_stats.append(stats)
        inputs.append({'f': f, 'Y': Y, 'kind': kind, 'rows': rows, 'noise_Y2': noise_Y2,
                       'stats': stats, 'fit_fn': fit_fn})

    pool = pooled_stats = pooled_lower = None
    if pooled:
        if len({line.kind for line in lines}) > 1:
            point, transfer = (', '.join(repr(line.label) for line in lines if line.kind == name)
                               for name in ('point', 'transfer'))
            raise ValueError(f"pooled needs lines of one kind: {point} are point, "
                             f"{transfer} are transfer")
        pool, pooled_stats, pooled_lower = _pool(lines, line_stats, gates, fc, f_lo, f_hi, spacing,
                                                 bands, alpha, tables)
        units = {_line_unit(tf, ch) for tf, ch, _ in specs}
        if not pool.measurement_type:
            pool.mass_reason = 'the lines are measured as different types'
        elif len(units) > 1:
            pool.mass_reason = 'the lines have different TF units'
        else:
            _fill_mass(pool, units.pop(), lines=lines)

    settings = {'measurement_type': measurement_type, 'fallback_type': fallback_type,
                'frf_kind': frf_kind, 'bands': bands,
                'f_range': list(f_range), 'spacing': spacing, 'alpha': float(alpha),
                'band_decay': bool(band_decay), 'pooled': bool(pooled),
                'estimator_version': ESTIMATOR_VERSION}
    return OverlapResult(fc, f_lo, f_hi, bands, settings, lines, pool,
                         _inputs={'lines': inputs, 'pooled': pooled_stats,
                                  'pooled_lower_bound': pooled_lower})


def _curves(tables, kind, spacing, bands, alpha, R):
    """The 16th, 50th and 84th percentile curves of the ``r`` table at ``R``, as
    ``invert_m`` reads them: interpolated in ``ln R``, made non-increasing in m and
    rescaled for ``alpha``. A ``(3, len(m_grid))`` array, NaN where ``invert_m`` drops
    an m, and everywhere when ``R`` is NaN."""
    out = np.full((3, len(tables['m_grid'])), np.nan)
    if not np.isfinite(R):
        return out
    Q = _interp_last(_float_array(_table(tables, kind, spacing, bands)['r']), tables['R_grid'], R)
    Q = np.fmin.accumulate(Q, axis=1)
    keep = np.all(np.isfinite(Q), axis=0)
    if keep.sum() >= 2:
        r_inf = Q[:, keep][:, -1:]
        out[:, keep] = r_inf + (Q[:, keep] - r_inf) * alpha_scale(alpha, spacing)
    return out


def evidence(result: OverlapResult, band_index: int, line: int | str = 0) -> dict:
    """The arrays behind one band's estimate, for one line or the pooled result.

    Three views: the correlation (the autocorrelation of ``|Y|^2/P - 1`` and
    its fitted Lorentzian, which give the width ``w`` and so the loss
    factor), the calibration curve (the variance route reads ``m`` off it)
    and the band's ``|Y|`` with its counted peaks and fitted modes.

    For a line, the arrays are those of its ``band_statistics``. For
    ``'pooled'``, ``rho`` is the bin-weighted mean over the lines that
    entered the pooled band, with its refitted Lorentzian, ``stat`` the
    median ``r`` over them, and ``mag_db`` the power mean of ``|Y|^2`` over
    all the lines; no peaks are counted on it, and the fitted modes are
    those of line 0.

    The curve is the ``r`` table for the line's kind at the band's final
    ``R = (f_hi - f_lo)/(eta*f_c)``, made non-increasing in m and rescaled
    for ``alpha``, as ``invert_m`` reads it. A band without a loss factor
    ('empty', 'noise') has NaN curves, and a band without statistics empty
    correlation arrays; every key is always present. A band rule 6 read as
    'noise' or 'empty' keeps its variance reading (``m``, ``m_lo``,
    ``m_hi``, ``stat``) without a curve, and ``lower_bound`` is then False
    (it is judged on the curve), for a line and for the pooled result
    alike, even where ``m_hi`` is inf.

    Returns a dict:

    - ``lags_hz``, ``rho``, ``rho_fit``: the fitted lags in Hz, the
      autocorrelation there and the fitted curve, all one length;
    - ``w_hz``, ``hw_bins``: the correlation half-width in Hz and in bins;
    - ``curve``: ``m_grid``, and the 50th, 16th and 84th percentile curves
      ``med``, ``lo`` and ``hi`` for the result's spacing model, with
      ``others``, ``{spacing: med}`` for the other two;
    - ``stat``: the band's ``r``;
    - ``m``, ``m_lo``, ``m_hi``: the variance route's overlap ``m_var`` and
      its interval (the headline ``m`` in a 'statistical' or 'undecided'
      band), NaN when the variance gives none;
    - ``lower_bound``: True when ``m`` is a lower bound: ``stat`` lies on
      the curve's flat part (for a pooled band of at least 3 lines, on the
      median curve's, or the bootstrap's 84th percentile is inf);
    - ``f``, ``mag_db``: the band's bins in Hz and ``20*log10|Y|`` there;
    - ``peaks``: indices into ``f`` of the counted peaks;
    - ``fit_fn``: the fitted natural frequencies in the band, in Hz;
    - ``regime``, ``reason``: the band's regime and reason.

    Args:
        result: an ``OverlapResult`` from ``estimate_overlap``.
        band_index: the band, an index into ``result.fc``.
        line: a line index into ``result.lines``, or 'pooled' for ``result.pooled``.

    Raises:
        IndexError: ``band_index`` is not a band of the result.
        ValueError: ``line`` is not a line of the result, or is 'pooled'
            when the result has no pooled estimate, or the result carries
            no inputs (it did not come from ``estimate_overlap``).
    """
    n_bands, n_lines = result.fc.size, len(result.lines)
    k = operator.index(band_index)
    if not 0 <= k < n_bands:
        raise IndexError(f"band_index {band_index} is out of range: the result has {n_bands} "
                         f"bands")
    if result._inputs is None:
        raise ValueError("evidence needs a result from estimate_overlap")
    pooled = result.pooled is not None
    choices = (f'0 to {n_lines - 1}' if n_lines > 1 else '0') + (" or 'pooled'" if pooled else '')
    if line == 'pooled' and pooled:
        lr, st, d = result.pooled, result._inputs['pooled'][k], result._inputs['lines'][0]
    elif isinstance(line, (int, np.integer)) and not isinstance(line, bool) and 0 <= line < n_lines:
        lr, d = result.lines[line], result._inputs['lines'][line]
        st = d['stats'][k]
    else:
        hint = ' (estimate with pooled=True for a pooled result)' if line == 'pooled' else ''
        raise ValueError(f"line must be {choices}, got {line!r}{hint}")

    nan = float('nan')
    i0, i1 = d['rows'][k]
    if lr is result.pooled:
        with np.errstate(divide='ignore', invalid='ignore'):
            power = np.mean([np.abs(x['Y'][i0:i1]) ** 2 for x in result._inputs['lines']], axis=0)
            good = np.isfinite(power)
            f, mag_db = d['f'][i0:i1][good], 10 * np.log10(power[good])
        peaks = np.zeros(0, dtype=int)
    else:
        _, _, keep = _band_fields(d['f'], d['Y'], i0, i1, BAND_RATIOS[result.bands])
        with np.errstate(divide='ignore'):
            f, mag_db = d['f'][i0:i1][keep], 20 * np.log10(np.abs(d['Y'][i0:i1][keep]))
        peaks = st.peaks if st is not None else np.zeros(0, dtype=int)
    fn = d['fit_fn']

    tables = load_tables()
    spacing, alpha = result.settings['spacing'], result.settings['alpha']
    c = result.fc[k]
    R = (result.f_hi[k] - result.f_lo[k]) / (lr.eta[k] * c)
    q16, q50, q84 = _curves(tables, lr.kind, spacing, result.bands, alpha, R)
    others = {sp: _curves(tables, lr.kind, sp, result.bands, alpha, R)[1]
              for sp in SPACINGS if sp != spacing}
    m = float(lr.m_var[k])
    if lr is result.pooled:       # judged on the curve, as for a line: none without a curve
        lower_bound = bool(np.isfinite(m) and np.isfinite(R)
                           and result._inputs['pooled_lower_bound'][k])
    else:
        lower_bound = bool(np.isfinite(m) and invert_m(
            lr.r[k], R, which='r', kind=lr.kind, spacing=spacing, bands=result.bands, alpha=alpha,
            tables=tables).lower_bound)
    empty = np.zeros(0)
    return {'lags_hz': empty if st is None else st.lags_hz,
            'rho': empty if st is None else st.rho,
            'rho_fit': empty if st is None else st.rho_fit,
            'w_hz': nan if st is None else st.w_hz,
            'hw_bins': nan if st is None else st.hw_bins,
            'curve': {'m_grid': np.asarray(tables['m_grid'], dtype=float),
                      'med': q50, 'lo': q16, 'hi': q84, 'others': others},
            'stat': float(lr.r[k]), 'm': m, 'm_lo': float(lr.m_var_lo[k]),
            'm_hi': float(lr.m_var_hi[k]), 'lower_bound': lower_bound,
            'f': f, 'mag_db': mag_db, 'peaks': peaks,
            'fit_fn': fn[(fn >= result.f_lo[k]) & (fn < result.f_hi[k])],
            'regime': lr.regime[k], 'reason': lr.reason[k]}
