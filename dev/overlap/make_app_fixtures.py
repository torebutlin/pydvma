"""Write the synthetic point-FRF fixtures the web app's Overlap spec loads.

``webui/tests/fixtures/overlap_point.dvma`` is one transfer-function-only
set named ``synthetic point``: a synthetic point mobility with n = 0.02
modes per Hz, loss factor 0.02 and mass 2 kg (seed 7), on a 1 Hz axis up
to 4500 Hz, unit ``(m/s)/N``.

With ``--big DIR`` the script writes ONLY ``DIR/overlap_big.dvma`` (the
committed fixture is left untouched, so the tree stays clean): three point
lines (seeds 1-3, same n and eta) on one 262 144-bin axis (df 0.2 Hz), for
timing the engine. ``DIR`` must lie outside the repository and is checked
before anything is written.

Usage: ``python dev/overlap/make_app_fixtures.py [--big DIR]``
"""
import argparse
import os
import sys

import numpy as np

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, REPO)

from pydvma import datastructure, options  # noqa: E402
from pydvma._overlap_sim import synthetic_frf  # noqa: E402

N, ETA, MASS = 0.02, 0.02, 2.0


def _save(filename, name, f, columns):
    """Save one TF-only set holding ``columns`` (a list of complex arrays)."""
    settings = options.MySettings(channels=len(columns) + 1, fs=2 * float(f[-1]))
    tf = datastructure.TfData(
        f, np.column_stack(columns), None, settings,
        units=['(m/s)/N'] * len(columns), test_name=name)
    ds = datastructure.DataSet()
    ds.add_to_dataset(tf)
    ds.save_data(filename=filename, overwrite_without_prompt=True)
    print(f'wrote {filename} ({os.path.getsize(filename)} bytes, {len(f)} bins)')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--big', metavar='DIR', help='write only overlap_big.dvma here (outside the repo)')
    args = ap.parse_args()

    if args.big:
        big = os.path.abspath(args.big)
        if os.path.commonpath([big, REPO]) == REPO:
            sys.exit('--big DIR must be outside the repository')
        os.makedirs(big, exist_ok=True)
        cols = []
        for seed in (1, 2, 3):
            fb, Yb = synthetic_frf(N, ETA, (0, 0.2 * 262144), 0.2, mass=MASS,
                                   rng=np.random.default_rng(seed))
            cols.append(Yb)
        _save(os.path.join(big, 'overlap_big.dvma'), 'synthetic point big', fb, cols)
        return

    f, Y = synthetic_frf(N, ETA, (0, 4500), 1.0, mass=MASS,
                         rng=np.random.default_rng(7))
    out = os.path.join(REPO, 'webui', 'tests', 'fixtures', 'overlap_point.dvma')
    _save(out, 'synthetic point', f, [Y])


if __name__ == '__main__':
    main()
