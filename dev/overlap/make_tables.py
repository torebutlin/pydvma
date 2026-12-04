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
over 5 to 1000, all 12 tables, 64 trials unless ``--trials`` says otherwise.
"""
import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
GRIDS = {
    'smoke': dict(m=[0.5, 2.0], R=[10.0, 40.0], trials=4),
    'full': dict(m=list(np.geomspace(0.1, 30, 15)), R=list(np.geomspace(5, 1000, 9)), trials=64),
}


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
                   help='trials per cell (default 4 for --smoke, 64 for --full)')
    p.add_argument('--notes', default='', help='text for the module docstring')
    args = p.parse_args(argv)

    sys.path.insert(0, str(REPO))     # this checkout's estimator, also in spawned workers
    from pydvma import _overlap_calib as cal

    g = GRIDS['smoke' if args.smoke else 'full']
    trials = args.trials if args.trials is not None else g['trials']
    t0 = time.perf_counter()
    last = [0.0]

    def progress(done, total):
        now = time.perf_counter() - t0
        if done == total or now - last[0] > 30:
            last[0] = now
            print(f'  {done}/{total} cells, {now:.0f} s', flush=True)

    print(f"{len(g['m'])} m x {len(g['R'])} R, 12 tables, {trials} trials per cell, "
          f'seed {args.seed}, {args.workers} workers', flush=True)
    tables = cal.generate_tables(g['m'], g['R'], trials=trials, seed=args.seed,
                                 workers=args.workers, progress=progress)
    cal.write_module(tables, args.out, notes=args.notes)
    print(f"wrote {args.out}: {tables['trials']} trials per cell, "
          f"{len(tables['filled'])} filled cells per table, "
          f"elapsed {tables['elapsed_s']:.1f} s", flush=True)


if __name__ == '__main__':
    main()
