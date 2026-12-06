# Overlap app round, 2026-12-06

This round adds the web app's hidden Overlap stage (modal overlap, reached
with `?overlap=1`), built to plan `dev/plans/2026-12-06-overlap-app-plan.md`.
This file is completed by the plan's last task; for now it holds the pyodide
timings and the findings recorded on the way.

## Timings

Measured with `webui/e2e/overlap.spec.ts` (the env-gated `timing` test),
running the real in-browser pyodide engine. Machine: Apple M4 Pro, 48 GiB,
macOS 27.2.1. Browser: the Playwright Chromium (chromium-1228, headless,
`@playwright/test` 1.61.1). Wall time is from the click on Calc (or on the
Kind change) until the five charts are visible.

Budgets: 5 s for the beam-sized set under pyodide, 1 s for one line of about
4500 bins, 1 s for one evidence open.

| Case | Bins x lines | First Calc (includes engine boot) | Warm recompute (Kind: transfer) | Budget |
|---|---|---|---|---|
| committed fixture `overlap_point.dvma` | 4500 x 1 | 4866 ms | 836 ms | 1 s |
| generated `overlap_big.dvma` | 262 144 x 3 | 5871 ms | 1372 ms | 5 s |

Notes:

- The fixture has 4500 bins, not 4501 (`arange(0, 4500, 1.0)`, as specified);
  the "4501-bin" budget is about the size class.
- The first Calc pays the engine boot (about 4 s here), so the warm
  recompute is the figure to compare with the budgets. Both warm figures are
  inside their budget. The warm figure is a live recompute after a Kind
  change, which re-runs the engine call but takes the transfer path (no
  mass), not a second click on Calc; one run each, not averaged.
- The big file was generated with
  `python dev/overlap/make_app_fixtures.py --big <dir outside the repo>`
  (11.7 MB). The test asserts the charts and a band appear, not that all
  three lines are visible.
- Evidence open (1 s budget): not measured; it waits for the evidence view
  (Task 9).

## Findings

**Mass interval understates its error at low mode count (core).** `LineResult.M_lo`/`M_hi` are `n_lo/(4 Re⟨Y⟩)` and `n_hi/(4 Re⟨Y⟩)` (`pydvma/overlap.py`, the mass block), so they carry only the density's interval, not the scatter of `Re⟨Y⟩` itself when a band holds a few modes (for Gaussian mode shapes the band mean of φ² over N modes scatters by about √((α−1)/N)). On the synthetic point FRF of the committed fixture (n 0.02 /Hz, η 0.02, M 2.0 kg, seed 7), the 501 Hz third-octave band ('separate', about 3 modes) shows M 13.7 kg (5.81–21.7), inside the ×4 gate and so displayed, against a true 2.0 kg; the 794 Hz band shows 0.675 kg (0.285–1.06). With three point lines pooled (seeds 7, 8, 9), the 1 kHz band shows 0.85 kg (0.58–1.1). The app reproduces the core's numbers exactly. A fix belongs in the core (widen the interval by the few-mode scatter, which would also hide most of these bands under the ×4 gate) and is outside this round's scope; it is Tore's call.
