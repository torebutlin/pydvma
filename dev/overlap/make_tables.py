"""Generate pydvma/_overlap_tables.py, the modal overlap calibration tables.

A thin command line around ``pydvma._overlap_calib.generate_tables`` and
``write_module``. Seeded and deterministic: the same flags give the same
module for any ``--workers``. Rerun it whenever ``ESTIMATOR_VERSION`` in
``pydvma/_overlap_stats.py`` changes.

Run from anywhere; the checkout this script sits in is the one imported:

    python dev/overlap/make_tables.py --smoke --out /path/to/scratch.py
    python dev/overlap/make_tables.py --full --workers 8

``--smoke``: m 0.5 and 2.0, R 10 and 40, all 12 tables, 4 trials.
``--full``: 15 m values log-spaced over 0.1 to 30, 9 R values log-spaced
over 5 to 1000, all 12 tables, 380 trials unless ``--trials`` says
otherwise: the shipped grid and trial count, so a rebuild with no
``--trials`` does not overwrite the shipped tables with noisier ones.
About two hours at 8 workers.

Trials per R: ``--trials`` is the count at the largest R. With
``--R-exponent p`` (default 0, the same count everywhere) a column of
smaller R draws ``ceil(trials * (R_max/R)**p)`` trials, at most
``--max-trials``. The pilot for the shipped tables measured the spread of
the median r falling only as about ``R**-0.26`` (not ``1/sqrt(R)``: r is a
fourth-moment statistic with heavy-tailed modal constants), while a
trial's cost grows about as ``R**0.6``; the allocation that buys the
least noise for the cost scales the trials as the spread over the square
root of the cost, about ``R**-0.6``, i.e. ``p`` near 0.6. The shipped
tables use ``p = 0``.
"""
import argparse
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
GRIDS = {
    'smoke': dict(m=[0.5, 2.0], R=[10.0, 40.0], trials=4),
    'full': dict(m=list(np.geomspace(0.1, 30, 15)), R=list(np.geomspace(5, 1000, 9)), trials=380),
}


def trials_by_R(trials, R_grid, exponent=0.0, max_trials=None):
    """Trial count per R: ``ceil(trials * (R_max/R)**exponent)``, at most ``max_trials``.

    Returns None (the same ``trials`` in every cell) when ``exponent`` is 0
    and there is no cap, else a list with one count per entry of ``R_grid``.

    Args:
        trials: trials at the largest R.
        R_grid: the R values.
        exponent: how fast the count grows as R falls.
        max_trials: None, or the cap on any count.
    """
    if exponent == 0 and max_trials is None:
        return None
    R_max = max(R_grid)
    out = [math.ceil(trials * (R_max / R) ** exponent - 1e-9) for R in R_grid]
    if max_trials is not None:
        out = [min(int(max_trials), t) for t in out]
    return [max(1, int(t)) for t in out]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    grid = p.add_mutually_exclusive_group(required=True)
    grid.add_argument('--smoke', action='store_true', help='tiny grid, a quick check')
    grid.add_argument('--full', action='store_true', help='the shipped grid')
    p.add_argument('--workers', type=int, default=os.cpu_count(), help='worker processes')
    p.add_argument('--out', default=str(REPO / 'pydvma' / '_overlap_tables.py'),
                   help='module to write')
    p.add_argument('--seed', type=int, default=0, help='base seed')
    p.add_argument('--trials', type=int, default=None,
                   help='trials per cell at the largest R (default 4 for --smoke, 380 for '
                        '--full, the shipped count)')
    p.add_argument('--R-exponent', type=float, default=0.0, dest='R_exponent',
                   help='trials scale as (R_max/R)**p below the largest R (default 0)')
    p.add_argument('--max-trials', type=int, default=None,
                   help='cap on the trials of any R column (default none)')
    p.add_argument('--notes', default='', help='text for the module docstring')
    args = p.parse_args(argv)

    sys.path.insert(0, str(REPO))     # this checkout's estimator, also in spawned workers
    from pydvma import _overlap_calib as cal

    g = GRIDS['smoke' if args.smoke else 'full']
    trials = args.trials if args.trials is not None else g['trials']
    by_R = trials_by_R(trials, g['R'], args.R_exponent, args.max_trials)
    t0 = time.perf_counter()
    last = [0.0]

    def progress(done, total):
        now = time.perf_counter() - t0
        if done == total or now - last[0] > 30:
            last[0] = now
            print(f'  {done}/{total} cells, {now:.0f} s', flush=True)

    per_cell = f'{trials}' if by_R is None else f"by R {', '.join(map(str, by_R))}"
    print(f"{len(g['m'])} m x {len(g['R'])} R, 12 tables, trials per cell {per_cell}, "
          f'seed {args.seed}, {args.workers} workers', flush=True)
    tables = cal.generate_tables(g['m'], g['R'], trials=trials, seed=args.seed,
                                 workers=args.workers, progress=progress, trials_by_R=by_R)
    cal.write_module(tables, args.out, notes=args.notes)
    print(f"wrote {args.out}: trials per cell {per_cell}, "
          f"{len(tables['filled'])} filled cells per table, "
          f"elapsed {tables['elapsed_s']:.1f} s", flush=True)


if __name__ == '__main__':
    main()
