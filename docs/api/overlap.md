# Overlap (modal overlap, loss factor and modal density)

!!! warning "Experimental"
    `pydvma.overlap` is under validation and its API may change. It is not
    exported from the top-level `pydvma` package: import it as
    `from pydvma import overlap`. The web app's hidden
    [Overlap stage](../web-logger/overlap.md) is built on it.

`estimate_overlap` takes a `TfData` and returns an `OverlapResult`, with one
`LineResult` per transfer-function line. Each holds, per band, the loss
factor, modal overlap, modal density and (for a calibrated point FRF) the
mass, with intervals, a regime and a reason. `evidence` returns the arrays
behind one band, and `synthetic_frf` builds a mobility with known answers:

```python
import numpy as np
from pydvma import datastructure, options, overlap

f, Y = overlap.synthetic_frf(0.02, 0.02, (0, 4500), 1.0, mass=2.0,
                             rng=np.random.default_rng(7))
tf = datastructure.TfData(
    f, Y[:, None], None, options.MySettings(fs=2 * f[-1], channels=2),
    units=['(m/s)/N'], test_name='synthetic point')
result = overlap.estimate_overlap(tf, measurement_type='vel', frf_kind='point')
line = result.lines[0]
print(line.regime[10], line.eta[10], line.m[10], line.M[10])
```

::: pydvma.overlap
    options:
      members:
        - estimate_overlap
        - evidence
        - line_mobility
        - looks_like_impulse
        - motion_per_newton
        - synthetic_frf
        - OverlapResult
        - LineResult
