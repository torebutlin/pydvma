"""Calibration tables for the modal overlap estimators: generation, storage and inversion.

Experimental: under validation; the API may change.

The band statistics of ``_overlap_stats.band_statistics`` (the fluctuation
variance ``r``, the Re+Im statistic ``s`` and the correlation width ``w``)
depend on the modal overlap ``m`` and on ``R``, the band's width in
half-power bandwidths (``R = band width / (eta*f)``), in ways that have no
closed form at finite band width. Woodhouse & Langley (2012), Acta Acustica
united with Acustica 98, 611, give the large-band limits only. So the
statistics are tabulated by Monte Carlo simulation over a grid of ``m``
and ``R``, through ``_overlap_sim.synthetic_frf`` and the same
``band_statistics`` the estimator uses, and the tables are inverted.

``generate_tables`` builds the tables, ``write_module`` stores them as the
generated module ``pydvma._overlap_tables`` (plain literals, so the browser
engine needs no package data), ``load_tables`` reads them back and checks
their estimator version, and ``invert_m`` and ``eta_bias`` read them.

Units: f in Hz, eta = 2*zeta, n in modes per Hz, m = n*eta*f.
"""
import importlib
import math
import time
import warnings
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq

from ._overlap_sim import SPACINGS, synthetic_frf
from ._overlap_stats import ESTIMATOR_VERSION, band_statistics

BAND_RATIOS = {'octave': 2.0, 'third-octave': 2 ** (1 / 3)}
"""Ratio of a band's upper to lower edge, by band ladder name."""

HW_GEN = 6.0
"""Frequency bins per half-power width ``eta*f`` in the generated FRFs."""

N_MAX_MODES = 3000
"""Largest expected mode count ``m*R`` in a band that is simulated.

Cells above it are too slow to simulate. They copy the cell with the
largest simulated ``R`` for the same ``m`` and are listed in the tables'
``'filled'``.
"""

_KINDS = ('point', 'transfer')
_F_C = 1000.0                   # band centre in Hz in generation
_RANGE = (0.7, 1.3)             # simulated axis at least this, as multiples of the band edges
_QUANTILES = (0.16, 0.5, 0.84)
_STATS = ('r', 's', 'w')
_QUANTILE_NAMES = ('16th', '50th', '84th')


def _cell_geometry(band, m, R):
    """Band edges, loss factor, mode density, bin width and simulated axis of one cell.

    The axis runs from ``min(0.7, ratio**-0.5)*f_lo`` to
    ``max(1.3, ratio**0.5)*f_hi``, so the sliding window of every band row
    (``f/sqrt(ratio)`` to ``f*sqrt(ratio)``) lies inside the data, as for a
    measured FRF that runs past the band.
    """
    ratio = BAND_RATIOS[band]
    f_lo, f_hi = _F_C / math.sqrt(ratio), _F_C * math.sqrt(ratio)
    eta = (f_hi - f_lo) / (R * _F_C)
    n = m / (eta * _F_C)
    df = eta * _F_C / HW_GEN
    f_range = (min(_RANGE[0], ratio ** -0.5) * f_lo, max(_RANGE[1], ratio ** 0.5) * f_hi)
    return ratio, f_lo, f_hi, eta, n, df, f_range


def _cell_cost(band, m, R):
    """Rough cost of simulating one FRF of a table cell.

    Returns the number of mode-by-bin terms ``synthetic_frf`` sums, the
    expected mode count over its mode range times the number of bins. The
    time per trial is roughly proportional to it.

    Args:
        band: a key of ``BAND_RATIOS``.
        m: modal overlap.
        R: band width in half-power bandwidths.
    """
    _, _, _, _, n, df, (lo, hi) = _cell_geometry(band, m, R)
    modes = n * (hi * 1.25 - lo * 0.75)       # synthetic_frf's default margin
    return modes * (hi - lo) / df


def _simulate_cell(task):
    """Per-trial ``(r, s, w_est/w_true)`` of one cell, as a ``(trials, 3)`` array.

    Module level, so a spawned worker process can import it.
    """
    kind, spacing, band, m, R, trials, entropy = task
    ratio, f_lo, f_hi, eta, n, df, f_range = _cell_geometry(band, m, R)
    rng = np.random.default_rng(np.random.SeedSequence(list(entropy)))
    out = np.empty((trials, 3))
    for k in range(trials):
        f, Y = synthetic_frf(n, eta, f_range, df,
                             spacing=spacing, shapes='gaussian', kind=kind, rng=rng)
        i0 = int(np.searchsorted(f, f_lo, side='left'))
        i1 = int(np.searchsorted(f, f_hi, side='left'))
        st = band_statistics(f, Y, i0, i1, ratio, kind)
        out[k] = st.r, st.s, st.w_hz / (eta * _F_C)
    return out


def _summarise(values):
    """Quantiles ``(3 quantiles, 3 stats)``, NaN-aware, and the fraction of NaN widths."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)      # an all-NaN column gives NaN
        q = np.nanquantile(values, _QUANTILES, axis=0)
    return q, float(np.mean(np.isnan(values[:, 2])))


def _plain(x):
    """Nested lists of Python floats, with every NaN the one ``math.nan`` object.

    One NaN object makes two tables that hold NaN in the same places compare
    equal with ``==``.
    """
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_plain(v) for v in x]
    x = float(x)
    return math.nan if math.isnan(x) else x


def generate_tables(m_grid, R_grid, *, kinds=_KINDS, spacings=SPACINGS,
                    bands=('octave', 'third-octave'), trials: int, seed: int,
                    workers: int = 1, progress=None,
                    trials_by_R: Sequence[int] | None = None) -> dict:
    """Tabulate the band statistics by Monte Carlo simulation.

    Each cell (kind, spacing, bands, m, R) simulates ``trials`` FRFs, or
    ``trials_by_R[R_index]`` when ``trials_by_R`` is given, with
    ``synthetic_frf`` (Gaussian mode shapes) around a band centred on
    ``f_c = 1000`` Hz with edges ``f_c*ratio**-0.5`` and ``f_c*ratio**0.5``:
    ``eta = (f_hi - f_lo)/(R*f_c)``, ``n = m/(eta*f_c)``, bin width
    ``eta*f_c/HW_GEN`` and an axis from ``min(0.7, ratio**-0.5)*f_lo`` to
    ``max(1.3, ratio**0.5)*f_hi``, so the sliding window of every band row
    lies inside the data, as for a measured FRF that runs past the band. It
    takes ``band_statistics`` over the band's rows and stores the 16th, 50th
    and 84th percentiles (NaN-aware) of ``r``, ``s`` and ``w_hz/(eta*f_c)``,
    the measured width over the true one.

    Every cell draws its trials from its own generator, seeded with
    ``numpy.random.SeedSequence([seed, kind_index, spacing_index,
    band_index, m_index, R_index])`` (indices into the arguments), so the
    result does not depend on ``workers``. A cell's trials are the first
    draws of that generator, so a cell run with more trials extends the
    same sequence. Cells with ``m*R > N_MAX_MODES`` are not simulated: they
    copy the largest simulated ``R`` for the same ``m`` (with its trial
    count) and are listed in ``'filled'``.

    The cost of a trial grows with ``R`` (about as ``R**0.6``), so
    ``trials_by_R`` lets small-R cells draw more trials than large-R ones.
    The spread of the median ``r`` was measured (in the pilot for the
    shipped tables) to fall only as about ``R**-0.26``, not ``1/sqrt(R)``:
    ``r`` is a fourth-moment statistic, set at low m by a few modes and the
    heavy tail of the modal constants.

    Returns a dict with ``'version'`` (``ESTIMATOR_VERSION``),
    ``'m_grid'``, ``'R_grid'``, ``'trials'``, ``'seed'``, ``'filled'`` (a
    list of ``[m_index, R_index]``), ``'elapsed_s'`` and ``'tables'``, and
    ``'trials_by_R'`` (a list of ints, one per R) when ``trials_by_R`` is
    given.
    ``'tables'`` maps ``'<kind>|<spacing>|<bands>'`` to a dict whose
    ``'r'``, ``'s'`` and ``'w'`` are each three m-by-R nested lists, for
    the 16th, 50th and 84th percentiles, and whose ``'w_nan'`` is an m-by-R
    nested list of the fraction of trials whose width fit was rejected.
    ``'s'`` is all NaN for a transfer FRF.

    Args:
        m_grid: modal overlaps, increasing.
        R_grid: band widths in half-power bandwidths, increasing.
        kinds: FRF kinds, from 'point' and 'transfer'.
        spacings: spacing models, from ``SPACINGS``.
        bands: band ladders, keys of ``BAND_RATIOS``.
        trials: simulated FRFs per cell, or the base count, stored as ``'trials'``, when ``trials_by_R`` is given.
        seed: base seed, a non-negative integer.
        workers: worker processes; 1 runs in this process.
        progress: None, or a callable ``progress(done, total)`` called after each simulated cell.
        trials_by_R: None for ``trials`` in every cell, or one trial count per entry of ``R_grid``.

    Raises:
        ValueError: an unknown kind, spacing or band, fewer than one trial,
            a ``trials_by_R`` whose length is not that of ``R_grid`` or
            with a count below one, or an m whose every cell is over
            ``N_MAX_MODES``.
    """
    t0 = time.perf_counter()
    m_grid = [float(m) for m in m_grid]
    R_grid = [float(R) for R in R_grid]
    for name, given, known in (('kind', kinds, _KINDS), ('spacing', spacings, SPACINGS),
                               ('bands', bands, tuple(BAND_RATIOS))):
        bad = [g for g in given if g not in known]
        if bad:
            raise ValueError(f"unknown {name} {bad}; expected from {known}")
    if trials < 1:
        raise ValueError(f"trials must be at least 1, got {trials}")
    if trials_by_R is None:
        per_R = [int(trials)] * len(R_grid)
    else:
        per_R = [int(t) for t in trials_by_R]
        if len(per_R) != len(R_grid) or min(per_R, default=1) < 1:
            raise ValueError(f"trials_by_R needs one count of at least 1 per R value "
                             f"({len(R_grid)}), got {list(trials_by_R)}")
    over = [[m * R > N_MAX_MODES for R in R_grid] for m in m_grid]
    last = []          # largest simulated R index per m
    for i, row in enumerate(over):
        sim = [j for j, o in enumerate(row) if not o]
        if not sim:
            raise ValueError(f"every cell of m = {m_grid[i]} is over N_MAX_MODES = {N_MAX_MODES}")
        last.append(sim[-1])
    filled = [[i, j] for i, row in enumerate(over) for j, o in enumerate(row) if o]

    cells = []
    for ki, kind in enumerate(kinds):
        for si, spacing in enumerate(spacings):
            for bi, band in enumerate(bands):
                for i, m in enumerate(m_grid):
                    for j, R in enumerate(R_grid):
                        if not over[i][j]:
                            cells.append(((ki, si, bi, i, j),
                                          (kind, spacing, band, m, R, per_R[j],
                                           (int(seed), ki, si, bi, i, j))))
    cells.sort(key=lambda c: -_cell_cost(c[1][2], c[1][3], c[1][4]) * c[1][5])  # costliest first
    results = {}
    total = len(cells)
    if workers <= 1:
        for done, (key, task) in enumerate(cells, 1):
            results[key] = _simulate_cell(task)
            if progress is not None:
                progress(done, total)
    else:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_simulate_cell, task): key for key, task in cells}
            try:
                for done, fut in enumerate(as_completed(futures), 1):
                    results[futures[fut]] = fut.result()
                    if progress is not None:
                        progress(done, total)
            except BaseException:          # a failed cell or Ctrl-C: drop the queued cells
                pool.shutdown(cancel_futures=True)
                raise

    nm, nR = len(m_grid), len(R_grid)
    tables = {}
    for ki, kind in enumerate(kinds):
        for si, spacing in enumerate(spacings):
            for bi, band in enumerate(bands):
                q = np.full((3, len(_STATS), nm, nR), np.nan)
                w_nan = np.full((nm, nR), np.nan)
                for i in range(nm):
                    for j in range(nR):
                        src = (ki, si, bi, i, last[i] if over[i][j] else j)
                        q[:, :, i, j], w_nan[i, j] = _summarise(results[src])
                tab = {name: _plain(q[:, s]) for s, name in enumerate(_STATS)}
                tab['w_nan'] = _plain(w_nan)
                tables[f'{kind}|{spacing}|{band}'] = tab
    out = {'version': ESTIMATOR_VERSION, 'm_grid': m_grid, 'R_grid': R_grid,
           'trials': int(trials), 'seed': int(seed), 'filled': filled,
           'elapsed_s': time.perf_counter() - t0, 'tables': tables}
    if trials_by_R is not None:
        out['trials_by_R'] = per_R
    return out


def write_module(tables: dict, path: str, *, notes: str = '') -> None:
    """Write calibration tables as a Python module of plain literals.

    The module defines ``VERSION``, ``M_GRID``, ``R_GRID``, ``TRIALS``,
    ``SEED``, ``FILLED`` and ``TABLES``, ``TRIALS_BY_R`` when ``tables``
    has ``'trials_by_R'``, and ``nan`` and ``inf`` so that non-finite
    values read back. Its docstring records the grid sizes, the trial count
    (per R when given), the seed, the elapsed time when ``tables`` has
    ``'elapsed_s'``, and ``notes``. ``load_tables`` reads it back.

    Returns None.

    Args:
        tables: tables in the form ``generate_tables`` returns.
        path: file to write, normally ``pydvma/_overlap_tables.py``.
        notes: free text added to the module docstring.
    """
    mg, Rg = tables['m_grid'], tables['R_grid']
    filled = [[int(i), int(j)] for i, j in tables.get('filled', [])]
    elapsed = tables.get('elapsed_s')
    per_R = tables.get('trials_by_R')
    per_R = None if per_R is None else [int(t) for t in per_R]
    if per_R is None:
        trial_line = (f"Monte Carlo trials per cell: {int(tables['trials'])}; "
                      f"seed: {int(tables['seed'])}.")
    else:
        trial_line = (f"Monte Carlo trials per cell, by R: {', '.join(map(str, per_R))} "
                      f"(base {int(tables['trials'])}); seed: {int(tables['seed'])}.")
    notes = notes.replace('\\', '\\\\').replace('"""', '\\"\\"\\"')
    doc = [
        'Calibration tables for the modal overlap estimators (Woodhouse & Langley 2012).',
        '',
        'GENERATED by dev/overlap/make_tables.py through',
        'pydvma._overlap_calib.write_module; do not edit by hand.',
        '',
        f"Estimator version: {tables['version']}.",
        f'Grid: {len(mg)} m values ({min(mg):g} to {max(mg):g}) x {len(Rg)} R values '
        f'({min(Rg):g} to {max(Rg):g}), {len(tables["tables"])} tables.',
        trial_line,
        f'Cells over N_MAX_MODES, copied from the largest simulated R: {len(filled)}.',
        f'Elapsed: {elapsed:.1f} s.' if elapsed is not None else 'Elapsed: not recorded.',
    ]
    if notes:
        doc += ['', notes]
    out = ['"""' + '\n'.join(doc) + '\n"""',
           "nan = float('nan')",
           "inf = float('inf')",
           '',
           f"VERSION = {str(tables['version'])!r}",
           f"TRIALS = {int(tables['trials'])!r}",
           f"SEED = {int(tables['seed'])!r}",
           *([f'TRIALS_BY_R = {per_R!r}'] if per_R is not None else []),
           f'M_GRID = {_plain(mg)!r}',
           f'R_GRID = {_plain(Rg)!r}',
           f'FILLED = {filled!r}',
           'TABLES = {']
    for key, tab in tables['tables'].items():
        out.append(f'    {key!r}: {{')
        for name in _STATS:
            out.append(f'        {name!r}: [')
            for qname, grid in zip(_QUANTILE_NAMES, tab[name]):
                out.append(f'            [  # {qname} percentile; rows m, columns R')
                out += [f'                {_plain(row)!r},' for row in grid]
                out.append('            ],')
            out.append('        ],')
        if 'w_nan' in tab:
            out.append("        'w_nan': [")
            out += [f'                {_plain(row)!r},' for row in tab['w_nan']]
            out.append('        ],')
        out.append('    },')
    out.append('}')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out) + '\n')


def _from_module(mod):
    """The tables dict held by a module ``write_module`` wrote."""
    out = {'version': mod.VERSION, 'm_grid': mod.M_GRID, 'R_grid': mod.R_GRID,
           'trials': mod.TRIALS, 'seed': mod.SEED, 'tables': mod.TABLES,
           'filled': getattr(mod, 'FILLED', [])}
    if hasattr(mod, 'TRIALS_BY_R'):
        out['trials_by_R'] = mod.TRIALS_BY_R
    return out


def load_tables(tables: dict | None = None) -> dict:
    """Load calibration tables and check that they match the estimator.

    Returns the tables as a dict in the form ``generate_tables`` returns,
    with ``'filled'`` present (empty when the input has none), and
    ``'trials_by_R'`` only when the tables carry per-R trial counts.

    Args:
        tables: tables in that form, or None to load the shipped module ``pydvma._overlap_tables``.

    Raises:
        RuntimeError: the tables were made for another ``ESTIMATOR_VERSION``.
    """
    if tables is None:
        tables = _from_module(importlib.import_module('pydvma._overlap_tables'))
    if tables.get('version') != ESTIMATOR_VERSION:
        raise RuntimeError(
            f"calibration tables are for estimator version {tables.get('version')!r} but the "
            f"estimator is version {ESTIMATOR_VERSION!r}; regenerate them with "
            "dev/overlap/make_tables.py")
    out = dict(tables)
    out.setdefault('filled', [])
    return out


def alpha_scale(alpha: float, spacing: str) -> float:
    """Factor that rescales a table made with Gaussian mode shapes to kurtosis ``alpha``.

    The leading term of a fluctuation statistic minus its large-overlap
    value scales with ``g(alpha) = alpha - 1`` for irregular ('wl') and
    even spacing and ``g(alpha) = alpha`` for random spacing (Woodhouse &
    Langley 2012). The tables use Gaussian shapes, ``alpha = 3``.

    Returns ``g(alpha) / g(3)``.

    Args:
        alpha: kurtosis of the mode shapes, ``<u^4>/<u^2>^2``.
        spacing: one of ``SPACINGS``.

    Raises:
        ValueError: ``spacing`` is not one of ``SPACINGS``.
    """
    if spacing not in SPACINGS:
        raise ValueError(f"spacing must be one of {SPACINGS}, got {spacing!r}")
    if spacing == 'random':
        return alpha / 3.0
    return (alpha - 1.0) / 2.0


@dataclass
class MInversion:
    """Modal overlap read from a calibration table.

    Attributes:
        m: the overlap where the median curve meets the statistic; the lower bound when ``lower_bound``.
        lo: where the 16th-percentile curve meets it; 0.0 below the grid.
        hi: where the 84th-percentile curve meets it; inf when ``lower_bound``.
        lower_bound: the statistic lies on the flat part, so ``m`` is a lower bound.
        in_domain: ``R`` lies in the table's grid and the statistic is not above the median curve at the smallest m.
    """
    m: float
    lo: float
    hi: float
    lower_bound: bool
    in_domain: bool


_ARRAYS = {}
_ARRAYS_MAX = 256


def _float_array(values):
    """``values`` (a grid or table of the tables, nested lists) as a read-only float array.

    Memoised by the identity of ``values``, since the inversion runs many
    times per band and rebuilding the array each time showed in a
    bootstrap. The cache keeps a reference to ``values``, so its id is not
    reused while cached; a table is treated as read-only once it has been
    read. An array is converted afresh and not cached.
    """
    if isinstance(values, np.ndarray):
        return np.asarray(values, dtype=float)
    hit = _ARRAYS.get(id(values))
    if hit is not None and hit[0] is values:
        return hit[1]
    if len(_ARRAYS) >= _ARRAYS_MAX:
        _ARRAYS.clear()
    out = np.array(values, dtype=float)
    out.flags.writeable = False
    _ARRAYS[id(values)] = (values, out)
    return out


def _table(t, kind, spacing, bands):
    key = f'{kind}|{spacing}|{bands}'
    if key not in t['tables']:
        raise ValueError(f"no calibration table for kind={kind!r}, spacing={spacing!r}, "
                         f"bands={bands!r}")
    return t['tables'][key]


def _interp_last(Q, grid, x):
    """Linear interpolation of ``Q`` along its last axis in ``ln(grid)``, ``x`` clamped.

    Only the two nodes around ``x`` are read, so NaN elsewhere stays out.
    """
    grid = _float_array(grid)
    if grid.size == 1:
        return Q[..., 0]
    lg = np.log(grid)
    lx = math.log(min(max(x, grid[0]), grid[-1]))
    j = int(np.clip(np.searchsorted(lg, lx) - 1, 0, grid.size - 2))
    t = (lx - lg[j]) / (lg[j + 1] - lg[j])
    if t <= 0:
        return Q[..., j]
    if t >= 1:
        return Q[..., j + 1]
    return Q[..., j] * (1 - t) + Q[..., j + 1] * t


def _solve(mg, curve, stat):
    """The m where a non-increasing ``curve`` equals ``stat``, clamped to the grid ends.

    Monotone cubic (PCHIP) interpolation in ``ln m``.
    """
    if stat >= curve[0]:
        return float(mg[0])
    if stat <= curve[-1]:
        return float(mg[-1])
    k = int(np.argmax(curve <= stat))          # first node at or below stat, k >= 1
    if curve[k] == stat:
        return float(mg[k])
    u = np.log(mg)
    p = PchipInterpolator(u, curve)
    return math.exp(brentq(lambda x: float(p(x)) - stat, u[k - 1], u[k]))


def invert_m(stat: float, R: float, *, which: str, kind: str, spacing: str, bands: str,
             alpha: float = 3.0, tables: dict | None = None) -> MInversion:
    """Read the modal overlap from a measured band statistic.

    Each percentile curve of the table is interpolated linearly in ``ln R``
    at ``R`` (clamped to the grid), made non-increasing in m by a running
    minimum, and rescaled for ``alpha`` around its value at the largest m,
    ``r_inf``: ``r_inf + (r - r_inf) * alpha_scale(alpha, spacing)``. The
    statistic falls as m rises, so the median curve gives ``m``, the 16th
    percentile ``lo`` and the 84th ``hi``, each solved by monotone
    interpolation in ``ln m``.

    When ``stat`` is at or below the 84th percentile at the largest m (the
    flat part), ``m`` is a lower bound: ``lower_bound`` is True, ``hi`` is
    inf, and ``m = lo``, the m where the 16th percentile meets ``stat`` (the
    largest m of the grid when ``stat`` is below that curve too). Above the
    curves at the smallest m: ``lo`` is 0.0 when ``stat`` exceeds the 16th
    percentile there, ``m`` is the smallest m and ``in_domain`` False when
    it exceeds the median, and ``hi`` is the smallest m when it exceeds the
    84th. ``in_domain`` is also False when ``R`` lies outside the grid.

    Returns an ``MInversion``; all NaN when ``stat`` or ``R`` is NaN or the
    table has fewer than two finite m rows at ``R``.

    Args:
        stat: the measured statistic, ``r`` or ``s`` of ``band_statistics``.
        R: the band width in half-power bandwidths, ``n_bins / hw_bins``.
        which: 'r' or 's'.
        kind: 'point' or 'transfer'.
        spacing: one of ``SPACINGS``.
        bands: a key of ``BAND_RATIOS``.
        alpha: kurtosis of the mode shapes; 3 for Gaussian shapes.
        tables: tables from ``load_tables``, or None for the shipped ones.

    Raises:
        ValueError: ``which`` is not 'r' or 's', ``which`` is 's' for a
            transfer FRF (where s is undefined), there is no table for the
            kind, spacing and bands, or ``alpha_scale`` is not positive.
    """
    if which not in ('r', 's'):
        raise ValueError(f"which must be 'r' or 's', got {which!r}")
    if which == 's' and kind == 'transfer':
        raise ValueError("the Re+Im statistic s is undefined for a transfer FRF; use which='r'")
    scale = alpha_scale(alpha, spacing)
    if not scale > 0:
        raise ValueError(f"alpha = {alpha} gives no fluctuation for spacing {spacing!r}")
    t = load_tables(tables)
    tab = _table(t, kind, spacing, bands)
    nan = float('nan')
    if math.isnan(stat) or math.isnan(R):
        return MInversion(nan, nan, nan, False, False)
    mg = _float_array(t['m_grid'])
    Rg = _float_array(t['R_grid'])
    Q = _interp_last(_float_array(tab[which]), Rg, R)     # (3, n_m)
    Q = np.fmin.accumulate(Q, axis=1)          # non-increasing in m, NaN ignored
    keep = np.all(np.isfinite(Q), axis=0)
    if keep.sum() < 2:
        return MInversion(nan, nan, nan, False, False)
    mg, Q = mg[keep], Q[:, keep]
    r_inf = Q[:, -1:]
    q16, q50, q84 = r_inf + (Q - r_inf) * scale
    in_domain = bool(Rg[0] <= R <= Rg[-1]) and not stat > q50[0]
    lower_bound = bool(stat <= q84[-1])
    lo = 0.0 if stat > q16[0] else _solve(mg, q16, stat)
    if lower_bound:
        return MInversion(lo, lo, math.inf, True, in_domain)
    m = _solve(mg, q50, stat)
    hi = _solve(mg, q84, stat)
    return MInversion(m, min(lo, m), max(hi, m), False, in_domain)


def eta_bias(m: float, R: float, *, kind: str, spacing: str, bands: str,
             tables: dict | None = None) -> tuple[float, float, float]:
    """Bias of the measured correlation width, from the calibration table.

    The width table is interpolated linearly in ``ln R`` and then ``ln m``,
    with both clamped to the grid. Divide a measured width by the median to
    correct it.

    Returns the 16th, 50th and 84th percentiles of ``w_est/w_true`` as a
    tuple of floats; NaN where the table has no width, or when ``m`` or
    ``R`` is NaN.

    Args:
        m: modal overlap.
        R: the band width in half-power bandwidths.
        kind: 'point' or 'transfer'.
        spacing: one of ``SPACINGS``.
        bands: a key of ``BAND_RATIOS``.
        tables: tables from ``load_tables``, or None for the shipped ones.

    Raises:
        ValueError: there is no table for the kind, spacing and bands.
    """
    t = load_tables(tables)
    tab = _table(t, kind, spacing, bands)
    if math.isnan(m) or math.isnan(R):
        return (float('nan'),) * 3
    W = _interp_last(_float_array(tab['w']), t['R_grid'], R)   # (3, n_m)
    w = _interp_last(W, t['m_grid'], m)
    return tuple(float(v) for v in w)
