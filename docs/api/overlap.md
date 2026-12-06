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
k = 7   # the 794 Hz third-octave band
print(f'{result.fc[k]:.0f} Hz, {line.regime[k]}: eta {line.eta[k]:.3f}, '
      f'm {line.m[k]:.2f}, M {line.M[k]:.2f} kg ({line.M_lo[k]:.2f}-{line.M_hi[k]:.2f})')
print(line.reason[10])
```

prints

```text
794 Hz, separate: eta 0.019, m 0.25, M 0.67 kg (0.29-1.06)
m from the variance of Re Y; undecided: the overlap's interval reaches below 0.5 (m 1.3, 16–84 % 0.46–2.5), so the peaks may be separate; mass not shown: its interval 1.3–18 kg is wider than ×4
```

The FRF was built with a mass of 2.0 kg. The 794 Hz band holds only a few
modes (about four), where the mass interval is narrower than its true error
(see the limits on the [Overlap stage page](../web-logger/overlap.md)); most
other bands of this example show no mass, because their interval is wider
than a factor of 4, as band 10's reason says.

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
