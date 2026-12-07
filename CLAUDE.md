# Working with Claude on pydvma

## Current focus (update when it changes)

**Hardware lessons learnt (USB audio host requirements, 2i2 Windows
behaviours, NI facts, the acquisition-vs-rig diagnosis method) are
consolidated in `dev/hardware-lessons-learnt.md` — read it before any
sound-card or lab-PC work; TODO.md's hardware section lists what is
still open.**

As of 2026-12-06 (Mac; PUSHED 2026-12-07 on Tore's "hidden online would
be fine", so Pages serves it at `/pydvma/app/?overlap=1` and the two docs
pages at `web-logger/overlap/` and `api/overlap/`, out of the nav; no
CHANGELOG entry yet): **the overlap tool's web app is built behind
`?overlap=1` and waits for Tore's review.** Spec `dev/plans/2026-12-04-overlap-tool-design.md`;
core `pydvma/overlap.py` (experimental, not exported; validation
`dev/2026-12-05-overlap-validation.md`); app plan
`dev/plans/2026-12-06-overlap-app-plan.md`, round doc
`dev/2026-12-06-overlap-app-round.md` (what landed, every decision,
timings, the final review). An Overlap stage gives per-band modal
overlap m, loss factor η, density n and mass M, with six regimes, five
charts, a band-evidence view and CSV/PNG/PDF saves; docs pages exist but
are out of the nav. **Task 12 (unhide: the tab, the nav, a CHANGELOG
entry) runs only on Tore's yes.** Open for him: the core's mass interval
understates its error at low mode count (round doc, Findings). Follow-ups
in TODO.md "Overlap app follow-ups (2026-12-06)". NB the figure font
(STIX Two Text subset) has no → ≥ ≤ ∞: printed text must stay inside
`FIGURE_FONT_METRICS` (the overlap figures have a guard test). NB a vite
dev server can serve a stale pre-bundled dep (504 "Outdated Optimize
Dep", e.g. jspdf): restart the `webui-dev` launch entry.

**v2.10.0 IS RELEASED END TO END (2026-12-01, Mac).** Tore uploaded
with twine; PyPI's wheel and sdist are byte-identical to the verified
build (sha256 e7a5e5c9… / dec2c73f…); master pushed (Pages serves the
same `index-QTgk6TBW.js`); tag `v2.10.0` is at the cut `8ae0108`
(lightweight) and pushed; the GitHub release "v2.10.0" (Latest) carries
the CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.10.0` engine
wheel referenced by the bundled `index-QTgk6TBW.js`, all 27
`pydvma/*.py` byte-identical to `v2.10.0` in both the fat and the engine
wheel, METADATA 2.10.0. A clean venv installing `pydvma[serve]==2.10.0`
from PyPI serves its own UI (engine wheel 200) and greets `{v:1,
pydvma:'2.10.0', journal:true, files:true}` (`files:false`
cross-origin). **The lab PCs upgrade by re-running their Setup bat as
administrator.** Nothing is pending on the release side. The cut, as
recorded before the upload: MINOR (Tore's call over a patch: `pydvma.analysis` gains
public names — `DECAY_NEEDS_DB`, `DECAY_DROP_RANGE`,
`DECAY_FLOOR_MARGIN_DB`, `DECAY_TAIL_FRACTION`, `CWT_DAMPING_END_SCALES`
— and damping outputs, and the band CSV gains columns). Carries the
damping noise floor, Best Match by card, publication figures, line
styles and the axis-ticks round below. Cut commit `8ae0108` (release:
v2.10.0); five sites bumped. First two-digit minor: nothing compares
pydvma versions as text (checked). Built in a clean detached worktree at
the cut (`npm ci`, `fetch-pyodide.sh`, `vendor:wheels`, `stage_webui`,
`build --sdist --wheel`): `verify_release.py 2.10.0` passes both traps
(`index-QTgk6TBW.js`, 27 `pydvma/*.py` byte-identical), `twine check`
passes, sha256 wheel e7a5e5c9… / sdist dec2c73f…, copied to `dist/` with
`dist/RELEASE_NOTES_2.10.0.md`. A CLEAN venv serves its own UI (engine
wheel 200), greets `{v:1, pydvma:'2.10.0', journal:true, files:true}`
(`files:false` cross-origin). Suites at the cut: pytest 1668/7, check
0/0, vitest 1616/1, Playwright 158 passed incl. BRIDGE_E2E and @engine
(run from the worktree with `PYTHONPATH` at it), mkdocs --strict clean.
NB four `session-journal.spec` tests failed first because ANOTHER
project's server (a surround_sound `tools/serve.js`) held port 8767;
they pass with `JOURNAL_PORT=8779` — check `lsof -iTCP:87xx` before
blaming a bridge spec.

As of 2026-11-30 (Mac; released as 2.10.0, above):
**axis ticks and grid lines fit their space, plus a grid − / + control**
(4C6 lab: a student's 1–24 kHz log PSD showed only 1000 and 10000).
Design/plan `dev/plans/2026-11-30-axis-ticks-*`; built subagent-driven
(8 tasks, each reviewed, plus a whole-change review and one fix wave).
One pure engine, `webui/src/lib/plot/ticks.ts` (`axisTicks`), sized in em
of the tick font (x 6 em, y 3 em, `TICK_EM`), so the screen (mono 10.5 px,
`monoMeasure`) and Save Figure (9 pt, `measureText`) decide alike at their
own sizes: log ≥ 1 decade labels 1-2-5 × 10ⁿ where they fit with lighter
lines at 2–9 × 10ⁿ (thinned decades keep a line); a log window under one
decade uses linear 1-2-5 steps; phase ladder (±180 → 90°/45°); greedy
thinning, never overlapping; kHz when a 'freq' axis's top ≥ 10 000 Hz and
ms when the whole 'time' window lies within 0.1 s of zero
(max(|lo|,|hi|) < 0.1 s), both decided from the domain
(`PlotModel.xQuantity/yQuantity`), so screen and figure agree; Nyquist
shares one step on both axes (the coarser pick when both keep two
numbers, else the finer, thinned labels kept as lines).
`buildPlot` returns tick `text`, `xMinor/yMinor` and resolved labels;
PlotSurface draws two weights (`CHROME.gridMajor`/`--grid-major` new, the
old faint colour is now the minor line); the Bode phase pane reserves the
coherence margin (`reserveRightAxis`) so both panes line up (pre-existing
38 px misalignment). Save Figure settles margins ↔ ticks (≤ 6 passes) and
draws the ticks its margins were measured from; a y end number touching a
corner x number is dropped (fixes the < 60 mm collision TODO). Toolbar
strip `grid − <level> +` per view (`ViewSlice.grid` −1..2, `setGrid`, not
in history, session only), carried to figures via `PlotModel.grid`; typed
limits say `x (s)`/`x (Hz)`. Damping charts use the engine, no control.
Live scope, navigator, OscCanvas untouched. Two residuals the last
review found (a single Nyquist number on small/coarse plots; 25000… ms
labels for a short window far from zero) were fixed on Tore's yes
(4972a7e, abcce64). Follow-ups in TODO.md "Axis tick follow-ups".
Suites: check 0/0, vitest 1616/1, Playwright 126 passed/32 skipped,
mkdocs --strict clean. Released as 2.10.0 (minor, Tore's call; see the
release block). NB Playwright
reuses any server already on 4173 (`reuseExistingServer`), so a stale
preview there would test an old build; use the `webui-dev` launch entry
(port 5174) for manual checks.

As of 2026-11-27 (Mac; committed, NOT pushed; CHANGELOG `## Unreleased`):
**line colour and thickness per line, and no more same-coloured sets**
(4C6 lab: two sets' lines came out one colour). Design/plan
`dev/plans/2026-11-27-line-style-*`. The bug: a new set's colours were
`(lines in tray + ch) % 12`, so log, delete, log again reused a survivor's
colours; now each line takes the least-used palette colour
(`leastUsedColors`; identical to the old rule when nothing was deleted).
The feature: a ⋯ at the RIGHT END of each data card's header (last, so the
hover-only cal/× cannot shift it under the pointer) opens
`LineStylePopover` — mounted on `document.body`, z-index 90 (above the
narrow drawer's 80, below dialogs' 330), Escape taken in the capture
phase so the drawer stays open — with the 12 palette colours and
thin/normal/bold (1/1.5/2.5 px) per line, Reset to automatic, no dashes.
Styles live on the set record (`colors`, `autoColors`, `widths`), go
through `actions.setLineStyle`/`resetLineStyles` (fit lines mirror the
colour; the document re-emits for autosave/journal), persist sparsely as
`ui.line_colors`/`ui.line_widths`, and are restored after every set of a
file is in, then `settleAutoColors` moves automatic lines off picked
colours. The legend key and the printed legend swatch follow the weight.
Also: a TF-only set's renamed channels now come back on reload. The
legend "snapping" students saw is the pre-2.9.0 drop jump (fixed in
2.9.0): the lab PCs need their Setup bat re-run. Suites: vitest 1570/1,
check 0/0, Playwright 124 passed/32 skipped, mkdocs --strict clean.
Reviewed by a fresh reviewer; follow-ups in TODO.md "Line colour and
thickness follow-ups".

As of 2026-11-24 (Mac; committed, NOT pushed; CHANGELOG `## Unreleased`,
no version bump): **the damping fits stop where the decay meets the
noise**, after vibration_apps' `shared/js/dsp/decay.js` (reverb app; Tore's
ask). Design/plan `dev/plans/2026-11-24-damping-noise-floor-*`. Bands
(`calculate_damping_by_band`): floor = last tenth, line from the loudest
block to floor + 10 dB, Schroeder integral cut at the crossover + tail
energy; EDT/T20/T30 flags `range`/`short`/`bent` (`DECAY_NEEDS_DB`,
16/B, `DECAY_DROP_RANGE`); T60 = first trusted of T30/T20/EDT else NaN;
onset start without a pretrigger (the app NEVER sends one). Peaks
(`_fit_modes_from_image`): per-bin floor, straight line through ln|S|
only above floor + 10 dB (≥3 frames); the CWT ignores its last
`CWT_DAMPING_END_SCALES` = 7 wavelet scales (FFT wrap brings the record's
start back there — the old free-floor model had hidden it). Evidence: 4C6
1 kHz octave 18.4 → 2.4 s; peaks Q error p90 10–14 % → 6–8 % over 30
seeds. App greys untrusted band cells, ticks each EDC's cut, CSV gains
range/cut/flags. Engine wheel rebuilt (2.9.1 name, byte-identical).
Suites: pytest 1668/7, vitest 1488/1, check 0/0, damping Playwright 2/2
@engine, mkdocs --strict clean. vibration_apps reverb reviewed: no bug
(22 decay tests pass); its crossover line stops at the first block within
10 dB of the floor, so a deep beat can end it early (Lundeby would
iterate).

Same day, later (Mac; committed, NOT pushed; CHANGELOG `## Unreleased`):
**Save Figure writes publication figures** — design
`dev/plans/2026-11-24-publication-figure-design.md`, plan `…-plan.md`,
mockups `dev/mockups/2026-11-24-publication-figure/`; built subagent-driven
(10 tasks, each reviewed, plus a whole-change review). A pure print renderer
(`webui/src/lib/export/printFigure.ts`, shared writers `printSvg.ts`, legend
`legendOverlay.ts`) re-lays the SAME `PlotModel`s through `buildPlot` in
quarter-point units: STIX Two Text subset renamed `Pydvma Figure Serif`
(`webui/scripts/subset-figure-font.py`, OFL) at 10 pt labels / 9 pt numbers
and legend, laid out for a printed width (Export stage, 160 mm default,
picks 90/140/160/190), shape per type (16:9, Bode 4:3 two panes 60/40,
Nyquist 1:1), taller only when labels or a below-axes legend need it
(`grownFor`). Legend inside the axes (presets, 'best' corner, else below).
PNG 600 dpi with pHYs (160 mm → 3780 px); PDF vector, font embedded (jsPDF
names it `Pydvma Figure Serif`). Damping charts save the same way
(`dampingFigure.ts`; the EDC marks each band's cut). On screen the legend
presets sit inside the axes frame (8 px; a drag may use the margins) and
the coherence label is no longer cropped. The screen-SVG export path is
gone. NB the PNG test of the embedded face needs a probe: macOS ships STIX
Two Text, so a failed `@font-face` would look identical (swap the bundled
TTF for Courier and check the PNG changes). Verified Chromium + Safari
27.2; Firefox not installed. Suites: check 0/0, vitest 1544/1, Playwright
BRIDGE_E2E 150/0 (+38 after the review fixes), mkdocs --strict clean.
Follow-ups in TODO.md "Publication figure follow-ups".

**v2.9.1 IS RELEASED END TO END (2026-11-09, Mac).** Patch, two web-app
changes: the stage tabs follow a measurement's order (Setup, Live,
Acquire, Time, Frequency, TF, Fit, Sonogram, Nonlin, Export;
`lib/stores/stages.ts`), and the iD44's pad tick and every message about
it say "−10 dB switch", as on its front panel (the label comes from the
profile's `pad_db`; test id `setup-ch-pad-{ch}` unchanged). Tore uploaded
with twine; PyPI's wheel and sdist are byte-identical to the verified
build (sha256 f81a1e59… / 8a89ac4c…); tag `v2.9.1` is at the cut
`4ce7adc` (lightweight) and pushed; the GitHub release "v2.9.1" (Latest)
carries the CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.9.1` engine wheel
referenced by the bundled `index-D-c9Igmw.js`, all 27 `pydvma/*.py`
byte-identical to `4ce7adc` in both the fat and the engine wheel,
METADATA 2.9.1. A clean venv installing `pydvma[serve]==2.9.1` from PyPI
serves its own UI (engine wheel 200), greets `{v:1, pydvma:'2.9.1',
journal:true, files:true}` (`files:false` cross-origin), and its native
`reference_tone_calibration` returns 0.0335 V/Pa. Built like 2.9.0 (clean
detached worktree, `npm ci`, vendored pyodide, `vendor:wheels`). Suites
at the cut: pytest 1657/7, vitest 1471/1, check 0/0, Playwright 145
passed incl. BRIDGE_E2E and @engine, mkdocs --strict clean. **The lab
PCs upgrade by re-running their Setup bat as administrator.** Nothing is
pending on the release side.

**v2.9.0 IS RELEASED END TO END (2026-11-09, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 866af551… / f1328833…); tag `v2.9.0` is at the cut `980e680`
(lightweight) and pushed; the GitHub release "v2.9.0" (Latest) carries
the full CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.9.0` engine wheel
referenced by the bundled `index-CnSVXJa1.js`, all 27 `pydvma/*.py`
(`acoustics.py` new) byte-identical to `980e680` in both the fat and the
engine wheel. A clean venv installing `pydvma[serve]==2.9.0` from PyPI
serves its own UI (engine wheel 200), greets `{v:1, pydvma:'2.9.0',
journal:true, files:true}` (`files:false` cross-origin), and its native
`reference_tone_calibration` returns 0.0335 V/Pa exactly with no false
clip warning. Built in a clean detached worktree at the cut after
`npm ci` + the vendored pyodide + `vendor:wheels`. Suites at the cut:
pytest 1657/7, vitest 1471/1, check 0/0, Playwright 145 passed incl.
BRIDGE_E2E and @engine, mkdocs --strict clean. **The lab PCs upgrade by
re-running their Setup bat as administrator.** Nothing is pending on the
release side. NB the app's terminal pane: twine's token prompt shows
nothing while pasting (the first attempt was Ctrl-C'd at the prompt).

As of 2026-11-09 (Mac, iD44 + M23 on the bench): **the Audient iD44 +
acoustics round is built, reviewed and live-verified; released as 2.9.0
(above).** Design
`dev/plans/2026-11-06-id44-acoustics-design.md`, plan `…-plan.md`, bench
notes `dev/2026-11-06-id44-bench.md`, user docs
`docs/web-logger/acoustics.md`, lessons `dev/hardware-lessons-learnt.md`
§7, follow-ups TODO.md "iD44 and acoustics follow-ups" + "Long-recording
follow-ups". What landed: the `audient_id44` profile (4 analogue
mic/line/inst preamps, 16 optical, 2 loopback; gain ranges WITH a minimum,
line −10..+50; pad 10 dB; preferred 48 kHz); per-channel
`input_gain_db`/`input_mode`/`input_pad`/`VmaxSC` (scalar = every
channel, unchanged for 2i2/U24/NI) with per-channel clip check, meters,
input-health warnings and Setup rows with top/bottom stop buttons;
`pydvma.acoustics` (A/C weighting, IEC bands, reference tone) + TS twin;
dB re 20 µPa, weighting and band overlays; calibration provenance
(`TimeData.channel_calibration`), calibrate-from-reference-tone, opt-in
carry-forward; long recordings (4 GiB `/engine` frames, `/ws` stays
256 MiB; journal never evicts the newest capture; >16 MiB container
members stored; permessage-deflate off; one-channel sonogram; restore
picks the newer of journal/IDB). Coordinator fixes from the bench:
`select_capture_fs` prefers the profile's `preferred_fs` (8 kHz from 48,
never a rate switch — a switch restarts the iD mixer); a stated gain may
go `GAIN_RANGE_SLACK_DB` = 2 dB past a knob's range (measured stops);
serve stamps `settings.device_name` with the opened sound card (Default-
row captures had none, so carry-forward silently never applied there).
**This unit's measured line-path stops** (DAW THRU out 3 = +18 dBu
reference): ch1–4 top +50.51/+50.46/+50.59/+50.46, bottom −9.92/−9.69/
−9.43/−9.21 dB, pad 9.98 dB; mic = line + 10 (assumed). Hardware check:
`dev/id44_hw_check.py --daw-thru-channel N [--line-gain-db G]`. NB the
iD app's routing is NOT persistent (3+4 had left DAW THRU between
sessions; the loop-back source was a mix). NB `MySettings(device=<name>)`
probes EVERY device's rate ladder by opening streams on macOS (it touched
a busy 2i2) — pre-existing, TODO; bench scripts pick by index.

As of 2026-11-04, late (Mac; `55bb514`, CHANGELOG `## Unreleased`, no
version bump): **Safari 27.2 JIT bug corrupted the in-browser engine.**
pyodide converts each JS number with one function (`isSafeInteger ?
PyLong : PyFloat`); once hot (~11-13 k calls) Safari's JIT reads a double
as a boxed int32 (its low 32 bits: 246.82 -> 1889785610, 10000.0 -> 0).
`np.asarray` on a typed-array JsProxy converts per element (JsProxy has
no buffer interface), so the 4C6 restore poisoned it at once: fit lines
at 10^9 Hz, Calc TF ZeroDivisionError. Fixed by packing payloads (JSON
text + raw bytes, `lib/worker/pack.ts` -> `engine._call_packed`); proved in
Tore's real Safari with `dev/safari-jit-probe` and an app-worker driver
(v2.8.4 reproduces his symptoms exactly; the fix is exact, even with the
JIT poisoned first). Playwright's WebKit 26.5 does NOT reproduce it:
`open -a Safari <local page>` + a page that POSTs results to a local
logger is the way to test in real Safari. Native engine never affected.
**Never let bulk JS numbers cross into pyodide one by one again.**

**v2.8.4 IS RELEASED END TO END (2026-11-04, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 703a7ebf… / 7c840af7…); tag `v2.8.4` is at the cut `92b1db8`
(lightweight) and pushed; the GitHub release "v2.8.4" (Latest) carries
the full CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.8.4` engine wheel
referenced by the bundled `index-BptLG-io.js`, all 26 `pydvma/*.py`
byte-identical to `v2.8.4` in both the fat and the engine wheel. A clean
venv installing `pydvma[serve]==2.8.4` from PyPI serves its own UI
(engine wheel 200), greets `{v:1, pydvma:'2.8.4', journal:true,
files:true}` (`files:false` cross-origin) and replays the student 1370 Hz
fit correctly. **The lab PCs upgrade by re-running their Setup bat as
administrator.** Nothing is pending on the release side. The cut, as
recorded before the upload: Built in a clean detached
worktree at the cut (another session was editing the shared checkout),
after `npm ci` + `fetch-pyodide.sh` + `vendor:wheels`: `verify_release.py
2.8.4` passes both traps (`index-BptLG-io.js`, 26 `pydvma/*.py`
byte-identical), `twine check` passes, runtime audit 0, the wheel's 59
files match 2.8.3's, sha256 wheel 703a7ebf… / sdist 7c840af7…; a CLEAN
venv serves its own UI (engine wheel 200), greets `{v:1, pydvma:'2.8.4',
journal:true, files:true}` (`files:false` cross-origin), and its engine
replays the student 1370 Hz fit correctly. Suites at the cut: pytest
1508/7, vitest 1304/1, check 0/0, Playwright 134 passed incl. BRIDGE_E2E
and @engine (run from the worktree with `PYTHONPATH` at it, so spawned
serves use the release package), mkdocs --strict clean. The push deployed
Pages: the live app serves the same `index-BptLG-io.js` and its engine
wheel's `pydvma/*.py` are byte-identical to the cut, so students can fit
in the browser app before the lab PCs upgrade (Setup bat as admin, after
the upload). Contents, from the round below:

As of 2026-11-04 (Mac; released as 2.8.4, above): **4C6 modal-fit round,
two fixes from Tore's student files** (`data/4c6_examples_problems/`, untracked, 128 MB). (1) Global
fit lines went 10-1000x off once the modes spanned ~250 Hz-1.4 kHz, and
Refine ran for minutes: `estimate_global_constants` solved in RECEPTANCE
(1/w^4 weighting for 'acc') and `_modes_band`'s quarter-of-span pad
reached 0 Hz, where the 1/w^2-amplified noise set every constant. Now
solved in measured units (columns unit-scaled) and the band pads each end
by its own mode (5*fn*zn, >= 5 % fn), which also keeps unfitted
neighbours out. Since round 7g (July); the local fit was never wrong.
(2) The fit chip with 20+ lines covered the plot and lost its ▾: compact
past 3 lines, ⊞ opens `FitTableDialog` (Copy = TSV), chip capped to the
plot with a scrolling list. Suites: pytest 1508/7, vitest 1304/1, check
0/0, fit.spec 2/2 @engine (engine wheel rebuilt, modal.py byte-identical),
mkdocs --strict clean. NB running two CPU-heavy numpy scripts beside the
app's native engine worker oversubscribes BLAS threads: a 1 s fit took
3+ minutes, which looked like a hang.

**v2.8.3 IS RELEASED END TO END (2026-10-28, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 9b2c706c… / d44bcae0…); tag `v2.8.3` is at the cut `486412b`
(lightweight) and pushed; the GitHub release "v2.8.3" (Latest) carries
the full CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.8.3` engine wheel
referenced by the bundled `index-DkrW93Zv.js`, all 26 `pydvma/*.py`
byte-identical to `v2.8.3` in both the fat and the engine wheel. A clean
venv installing `pydvma[serve]==2.8.3` from PyPI serves its own UI
(engine wheel 200), greets `{v:1, pydvma:'2.8.3', journal:true,
files:true}` same-origin (`files:false` to another origin), and converts
`beam_data_TF.npy`. **The lab PCs upgrade by re-running their Setup bat
as administrator** (see the 2.8.0 block). Nothing is pending on the
release side. The cut, as recorded before the upload (`486412b`, from a
vibration_apps session on Tore's ask). Patch, one fix (`c84beed`): old `.npy` files whose
settings were pickled with `format` as the numpy type (`numpy.int16`; the
4C6 `beam_data*.npy` of Oct 2022, copied into every year's Demos) failed
the app's Load Data, "Object of type type is not JSON serializable":
load_data read them but the JSON manifest cannot hold a type.
`MySettings.__setstate__` now keeps a type by its name. All 518 `.npy` on
Tore's teaching OneDrive were scanned through `legacy_to_dvma`: 492
datasets convert, 27 failed before (all the beam files), 25 in
`Python/pydvma_backup*` are pre-pydvma pickles (`measurement`,
`oscilloscope`, `data_saver_trial`, `pydvma.logdata`) that cannot be
unpickled at all. Built after `npm ci` in the documented order:
`verify_release.py 2.8.3` passes both traps (`index-DkrW93Zv.js`, 26
`pydvma/*.py` byte-identical), `twine check` passes, runtime audit 0,
sha256 wheel 9b2c706c… / sdist d44bcae0…; a CLEAN venv serves its own UI
(engine wheel 200), greets `{v:1, pydvma:'2.8.3', journal:true,
files:true}`, and its Load Data opens `beam_data_TF.npy` from the working
folder (one 20 s set, its TF on the TF tab). Suites: pytest 1485/7,
vitest 1303/1, check 0/0, Playwright 133 passed incl. BRIDGE_E2E and
@engine, mkdocs --strict clean. `dist/RELEASE_NOTES_2.8.3.md` written.

**v2.8.2 IS RELEASED END TO END (2026-10-28, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 a2da37d2… / c601d2d0…); tag `v2.8.2` is at the cut `79085fe`
(lightweight) and pushed; the GitHub release "v2.8.2" (Latest) carries
the full CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.8.2` engine wheel
referenced by the bundled `index-M7TDzGqR.js`, all 26 `pydvma/*.py`
byte-identical to `v2.8.2` in both the fat and the engine wheel. A clean
venv installing `pydvma[serve]==2.8.2` from PyPI serves its own UI
(engine wheel 200) and greets `{v:1, pydvma:'2.8.2', journal:true,
files:true}` same-origin (`files:false` to another origin). **The lab PCs
upgrade by re-running their Setup bat as administrator** (see the 2.8.0
block). Nothing is pending on the release side. The cut, as recorded
before the upload: Patch: 4C6 modal-lab fixes in
the served app, found by the divc_labs 4C6 notebook session with the mock
driver. (1) A tray rename changed only the card (`selection.rename`), so
a restore or Load Data brought `set_<time>` back: `actions.renameSet` now
renames the source item's `test_name` (setItemMeta), the set's derived
items (materialised + lineage-linked, not a twin's), its Modal fit card
and the ModalData name, then re-emits; `actions.renameChannel` re-emits
for channel labels (both wired like onDeleteSet). (2) A shared-pole Fit
with lines hidden started a new model and silently dropped every mode:
Tore chose "fit into the model" — once a model has modes, Fit uses the
model's lines hidden or not (`modelFitSpecs`); visible lines choose only
a first fit; a Fit that still replaces modes (another set under 'sets')
pushes Undo + toast; Fit card note `all N lines (model)`. (3) The freq
navigator's min field kept a refused number (min typed above max), so the
next edit committed against the hidden old edge: `lib/plot/bandEdit.
typedBand` moves the band keeping its width (ratio on log) and the field
resets when nothing commits. The reported "`logger.data` lags a Save" was
NOT a bug: the notebook session's first harness script lacked a
`__main__` guard, so the macOS-spawned engine worker re-ran it and left an
orphan serve polling the same `cmd_*.py` folder, which answered the
checks from its own journal; pinned anyway by a Session.data pytest.
Built after `npm ci` in the documented order: `verify_release.py 2.8.2`
passes both traps (`index-M7TDzGqR.js`, 26 `pydvma/*.py` byte-identical),
`twine check` passes, sha256 wheel a2da37d2… / sdist c601d2d0…; a CLEAN
venv serves its own UI (engine wheel 200), greets `{v:1, pydvma:'2.8.2',
journal:true, files:true}`, and rename / hidden-line Fit / typed band all
behave live. Suites: pytest 1483/7, vitest 1303/1, check 0/0, Playwright
133 passed incl. BRIDGE_E2E and @engine, mkdocs --strict clean.
`dist/RELEASE_NOTES_2.8.2.md` written.

**v2.8.1 IS RELEASED END TO END (2026-10-26, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 7a62f84f… / ae91613c…); tag `v2.8.1` is at the cut `3eac206`
(lightweight) and pushed; the GitHub release "v2.8.1" (Latest) carries
the full CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.8.1` engine wheel
referenced by the bundled `index-DLGkpFLZ.js`, all 26 `pydvma/*.py`
byte-identical to `v2.8.1` in both the fat and the engine wheel. A clean
venv installing `pydvma[serve]==2.8.1` from PyPI serves its own UI
(engine wheel 200), greets `{v:1, pydvma:'2.8.1', journal:true,
files:true}` same-origin (`files:false` to another origin), honours the
notebook folder as `save_dir`, and `apply_settings(MySettings(...))`
works (it takes a MySettings, not a dict: a dict prints an empty
summary). **The 3C6 lab PCs upgrade by re-running `Setup_3C6_PC.bat` as
administrator** (see the 2.8.0 block). Nothing is pending on the release
side. Patch, two 3C6 lab fixes in the served app: (1) the Save dialog's
name kept only the last typed letter: FileDialog's focus/select
`$effect` read `name`, so each keystroke re-ran it and re-selected; now
`untrack`ed, selects once. The e2e had typed with `fill` (whole value at
once), which can never show it; the new served test types key by key
(`pressSequentially`). (2) The header's Save Figure only switched to the
Export stage ("nothing happens"): it now runs App's `saveFigure` from
any stage through the served Save dialog (a prompt elsewhere), using the
shared `figureOptions` store (lib/export/figureSave.ts; the Export card
unmounts with its stage). One dialog for PNG+PDF; a typed `.pdf`/`.png`
picks the format (FileDialog `extensions`) instead of `name.pdf.png`.
Also dompurify 3.4.16 -> 3.4.17 (lockfile only; runtime audit 0; the
vite/vitest dev advisories are still open). Suites at the cut: pytest
1482/7, vitest 1283/1, check 0/0, Playwright 132 passed incl.
BRIDGE_E2E and @engine, mkdocs --strict clean. NB the Browser pane, when
hidden, delays a PNG figure save (rAF-bound rasteriser) by seconds:
53 ms when visible.

**v2.8.0 IS RELEASED END TO END (2026-10-22, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 9d76013b… / f6137be4…); tag `v2.8.0` is at the cut `4aeba45`
(lightweight) and pushed; the GitHub release "v2.8.0" (Latest) carries
the full CHANGELOG body and both files, so Zenodo archives it. Trap 3
re-checked on the DOWNLOADED wheel: embedded `pydvma-2.8.0` engine wheel
referenced by the bundled `index-rcc8MliI.js`, all 26 `pydvma/*.py`
byte-identical to `4aeba45` in both the fat and the engine wheel. A clean
venv installing `pydvma[serve]==2.8.0` from PyPI serves its own UI
(engine wheel 200), greets `{v:1, pydvma:'2.8.0', journal:true}`, honours
`launch(save_dir=)`, and `apply_settings` works. NB right after the
upload pip saw no 2.8.0 for a minute (a stale CDN edge of the JSON simple
index; `/pypi/pydvma/json`'s top-level "latest" also still said 2.7.1) —
retry, or check the per-version JSON, before suspecting the upload.
**The 3C6 lab PCs upgrade by re-running `Setup_3C6_PC.bat` as
administrator** (divc_labs `3C6/LAB_bat_files`: `pip install --upgrade
pydvma[full] ...` into the shared `C:\ProgramData\anaconda3\envs\pydvma`,
then prints the version). NOT a user-prompt `pip install`: that lands in
the roaming user site, which `Start_3C6.bat` ignores
(`PYTHONNOUSERSITE=1`); `Start_3C6.bat` itself never upgrades pydvma, it
only refreshes the notebook and `lab_3c6.py`. Nothing is pending on the
release side. MINOR:
carries the cloud session's lab-feedback round that missed 2.7.1 (working
folder `launch(save_dir=)` / `Session.save_dir` / `--save-dir` /
`pydvma.savefolder`; Clean Impulse/Resample over all sets; fit chip
An/φn; narrow rail chip × and drawer close; global fit residues fade,
`fade_residues=True` a new Python default). The cloud session had already
merged its branch to master itself (`18950f1`, chip × wired to
`onDeleteSet`) before this session's own merge finished — that local
merge was aborted and master fast-forwarded; this session's extra
(`a6e3bb3`: `window.__dataset` hook, the rail-chip test now checks the
document empties, the orphaned-engine-worker TODO) sits on top. Built
after `npm ci` in the documented order; `verify_release.py 2.8.0` passes
both traps (engine wheel `pydvma-2.8.0` referenced by the bundled
`index-rcc8MliI.js`; 26 `pydvma/*.py` byte-identical, `savefolder.py`
new); `twine check` passes; a CLEAN venv install serves its own UI
(engine wheel 200), greets `{v:1, pydvma:'2.8.0', journal:true,
files:true}` to a same-origin client (`files:false` to another origin,
the guard), honours `launch(save_dir=)`, and `apply_settings` works.
Suites at the cut: pytest 1482/7, vitest 1277/1, check 0/0,
Playwright 131 passed incl. BRIDGE_E2E and @engine (after a test-only
fix: `server-files.spec.ts`'s Choose-location test read the disk the
instant the dialog closed, before the server had written the file; it
lost that race mid-suite, and its closing page abandoned the write so
the next test found no run2.dvma — it now waits for the Saved toast like
its sibling), mkdocs --strict clean. Each full BRIDGE_E2E run here still
leaves ~18 orphaned `/engine` workers (TODO).

**v2.7.1 IS RELEASED END TO END (2026-10-22, Mac).** Tore uploaded with
twine; PyPI's wheel and sdist are byte-identical to the verified build
(sha256 cd59d6c6… / 60c47043…); tag `v2.7.1` is at the cut `cbdff53`
(lightweight) and pushed; the GitHub release "v2.7.1" carries the full
CHANGELOG body and both files, so Zenodo archives it. Trap 3 re-checked on
the DOWNLOADED wheel: embedded `pydvma-2.7.1` engine wheel referenced by
the bundled `index-wus7F1cz.js`, all 25 `pydvma/*.py` byte-identical to
`cbdff53` in both the fat and the engine wheel. A clean venv installing
`pydvma[serve]==2.7.1` from PyPI serves its own UI (engine wheel 200),
greets `{v:1, pydvma:'2.7.1', journal:true}`, and `apply_settings`
works. Lab install: `pip install --upgrade "pydvma[serve,soundcard]"`.
Patch, Tore's call (borderline, said in the CHANGELOG: the CWT's
automatic band moves in Python and `analysis.LOG_FREQ_DECADES` is new).
Carries the tray-× fix below plus the 2026-10-21 cloud round. Suites at
the cut: pytest 1452/7 skipped, vitest 1266/1, check 0/0, Playwright 127
passed incl. BRIDGE_E2E and @engine, mkdocs --strict clean.
**NOT in 2.7.1: the cloud session's five commits** (working-folder
save/load on disk `aac8e3a`, Clean Impulse/Resample per set `cad63a6`,
global-fit residues fade `e4223e0`, fit chip An/phi_n `c8c99f9`, narrow
rail chip delete `eb126de`); they ship in 2.8.0, above.
`npm audit` shows 3 DEV-ONLY advisories not in the GitHub alert list
(vite 6.4.3 dev server/launch-editor, high; vitest's @vitest/mocker,
moderate): the shipped bundle has none of it, but the fix needs the
EXACT `"vite": "6.4.3"` pin moved (6.4.5) and vitest 4.1.12.

**v2.7.0 IS RELEASED END TO END (2026-10-16, Mac).** Tore uploaded
`dist/` with twine; PyPI's wheel and sdist are byte-identical to the
verified build (sha256 6425aae7… / 07b080d1…); tag `v2.7.0` is at the cut
`35ae762` (lightweight, like v2.6.0) and pushed; the GitHub release
"v2.7.0" carries the full CHANGELOG body and both files, so Zenodo
archives it. Trap 3 re-checked on the DOWNLOADED wheel: embedded
`pydvma-2.7.0` engine wheel referenced by the bundled `index-ZrS5bZpt.js`,
all 25 `pydvma/*.py` byte-identical to tag v2.7.0 in both the fat and the
engine wheel. A clean venv installing `pydvma[serve]==2.7.0` from PyPI
serves its own UI (engine wheel fetched 200), greets
`{v:1, pydvma:'2.7.0', journal:true}`, and `apply_settings` works. Lab
install: `pip install --upgrade "pydvma[serve,soundcard]"`. Nothing is
pending on the release side.

As of 2026-10-22, later (remote Linux session; merged to master AFTER
the 2.7.1 cut, so NOT in 2.7.1: CHANGELOG `## Unreleased` above it, no
version bump): **four lab-feedback items.** (1) **The served app saves and loads
in a WORKING FOLDER on disk** (`pydvma/savefolder.py`, `/engine` ops
`files_info/list/set_dir/save/read`, guarded by `is_local_app_request`:
Origin netloc == Host and a loopback host, so another site and DNS
rebinding are refused; extension whitelists). Defaults to the notebook's
folder for `dvma.launch` (`save_dir=`, `Session.save_dir`) and the cwd
for `pydvma-serve` (`--save-dir`); the header pill moves it; Save opens
`FileDialog.svelte` on it, whose **Choose location…** saves ONE file
elsewhere without moving it; nothing is replaced without asking. Edge
had put every save in Downloads. e2e `server-files.spec.ts` (port 8770).
NB `/ws` and `/engine` still accept any Origin (pre-existing; the
`?enginehost=` e2e relies on it). (2) **Clean Impulse and Resample
follow the shared dataset dropdown** (All sets by default;
`actions.setImpulseClean`, `actions.resampleSets` with ONE Undo); they
acted on the highlighted-or-first set. (3) **The global fit line no
longer runs off the axis ends**: its two residues (RH, RL/w²), solved on
the modes' padded band, were drawn over the whole axis (~75 dB off on a
clean SDOF). `reconstruct_transfer_function_global(fade_residues=True)`
(Python default too) applies them in full in the band and fades them
over one octave beyond (`_residue_fade`, growth-compensated, no step);
a band with < `max(4, N+2)` points widens to its NEAREST points
(`_nearest_rows`) instead of the whole noisy axis, and one with
< 2·(N+2) points gets no residues (`RESIDUE_MIN_POINTS_PER_UNKNOWN`).
Clipping the line to the band was tried first and rejected: for a light
mode the band is ±5 % of fn (a 2-point line on a coarse axis), and a
modes-only extension steps up to 20 dB where residues matter. The fade
exposed a WRONG TF TYPE that the residues used to hide near the peak, so
the CHANGELOG tells users to check it. The fit chip also shows each
mode's `An` and `φn` (per line when several; `constantsFromMatrix`,
`fitColumnLabels`). (4) **Narrow rail chips have a corner ×**
(`onDeleteSet`, i.e. `actions.removeSet`) **and the tray drawer a close
×** (`tray-close`); a tray card's hover-only × shows on touch screens.
Merged with master's tray fix and the 2.7.1 release (the rail chip's ×
goes through `onDeleteSet`, so it does not bring the accumulating-save
bug back): `derived-save.spec.ts` now saves and
loads through the working-folder dialog (each serve gets `--save-dir`),
5/5 incl. master's lab-sequence spec. **NB the served-config trick for
`@engine` specs now meets the working-folder dialog wherever a spec
waits for a `download` or `filechooser` (e.g. the damping CSV, multiset
loads): those time out there by design, as the IndexedDB-autosave
checks always did.** Suites: pytest 1469 (same 6 env failures), vitest
1277/1, check 0/0, mkdocs --strict clean, Playwright preview with
BRIDGE_E2E 102 passed / 9 env failures (six `files.spec` imports, two
pyodide-forced `engine-native`, the BLA bridge analysis: no pyodide
runtime here), served Clean Impulse + Resample specs green. Engine
wheel not rebuilt here (modal.py/engine.py changed; CI rebuilds it for
Pages; `vendor:wheels` before any release as always).

As of 2026-10-22 (Mac, released as 2.7.1, above): **the tray × now removes a set from
the saved data.** 3C6 lab report: "log, save, delete, log again — the
next save has the old data too", and the coupled-beam prediction failed.
Root cause: the data set card's × called `selection.removeSet`, which
removed only the CARD; the item stayed in the document, `working` and
`derived`, so every later Save/export/autosave/journal post/restore
carried every deleted set (and Save re-materialised its FFT/TF). Now
`actions.removeSet` → `detachSets` (the removal core `removeBlaRun`
already had), which also sweeps other items linked to the set's lineage
unless a staying set shares it. e2e in `derived-save.spec.ts` replays
the lab sequence through a real serve and FAILS without the fix (second
file time/freq/tf = 2). In divc_labs, `lab_3c6.coupled_TF` took each
beam file's FIRST TF, i.e. the session's 2 s noise TF from both files
on 2.7.0; it now takes each file's NEWEST measurement (`beam_tf`) and
prints which, so 2.7.0 lab files still work (`950e03f`). Tore's lab
files are in `data/not-working-examples/2026-10-22-3c6-set3/` and
confirm it: time sets grow 1→16 across the session's saves, and
`coupled_prediction.dvma` holds the 10:55 2 s noise TF twice; the new
`coupled_TF` on the 11:27/11:28 files uses the two 9001-point hammer
TFs. (Files dropped from the RDP client sit in its app container, which
macOS blocks from every tool — ask for a copy into the repo.)
Follow-ups in TODO.md ("Tray-delete follow-ups").

As of 2026-10-21 (remote Linux session, CHANGELOG `## Unreleased`, no
version bump): **the frequency navigator's zoom miniature is legible and
its buttons are worded.** Tore saw a "weird blue box" above the strip
after ⤢ in the Fit stage: the scope ribbon's track composited to within
~4 levels of the card background (light AND dark), so only the scope
band showed. The ribbon now has an outlined track, a faint full-range
trace, end labels and a funnel down to the strip; the head reads
**‹ peak / peak › / zoom to band** (stable label, lit while zoomed;
`aria-label`s "previous/next peak" since both would otherwise be named
"peak"); the head row wraps below ~430 px. New e2e in `freq-nav.spec.ts`
checks VISIBLE pixels right of the ribbon band (pre-fix 0.00 ink,
fixed ~0.18; park the pointer first, or the toolbar's axis popover lands
on the clip). Checked by screenshot: Fit/TF/log-x/Nyquist/Bode, light,
dark, narrow. Suites here: check 0/0, vitest 1246/1, Playwright 71 passed
with the known engine-only failures (`@engine` and six `files.spec`
imports, which now run through `file_to_dvma` — CDN blocked in this
container), mkdocs --strict clean. Pure webui, no engine wheel rebuild.
Same day, second ask: **actionable toasts (Undo etc.) get a × close**
(`ToastOptions.closable`, default true; the four restore/reload offers
pass `closable: false` because their own Dismiss deletes or means
something). Tore's trigger was Refine's far-move warning, which only had
Undo and so sat there. `window.__toasts` joins `__viewState` behind
`?fixture=1`; new `e2e/toast.spec.ts`. Suites: vitest 1249/1, Playwright
73 passed (same six engine-only `files.spec` failures) + BRIDGE_E2E
session-journal/derived-save 8/8 (needed `pip install -e ".[serve]"` here).
Third ask: **STFT/CWT each remember their sono freq axis**
(`viewState.switchSonoMethod`, `sonoMethodAxes` memo of y window + lin/log;
time shared; no history), and **log frequency axes open three decades
below their top** (Tore chose /1000 over his /100: /100 hid everything
below ~240 Hz at 48 kHz). One rule, two twins: `analysis.LOG_FREQ_DECADES`
sets the CWT's AUTOMATIC band (`max(4·max(1,w0/6)/T, f_max/1000)`, a lone
f_max moves it; Python default changes, CHANGELOG says so; a 30 s 3 kHz CWT
0.13 → 1.2 Hz) and `webui/src/lib/plot/logFloor.ts` opens the plot builder's
log-x, the sono log-y, the live scope and the navigator strip (which was
LINEAR under a log plot whenever data started at 0 Hz). A committed
positive lower limit always stands; gesture guardrails use the true first
positive bin so a pan still reaches below the floor (also fixes log-x pans
being stuck at the current lower bound). The old "30 s at 48 kHz ~16 GB"
docstring figure was wrong (6.4 GB; now 3.7 GB). **Useful here: with
`pip install -e ".[serve]"`, `pydvma-serve --port 8790` plus a temporary
Playwright config pointing baseURL at it runs the `@engine` specs through
the NATIVE engine, sidestepping the blocked pyodide CDN** (only pyodide-
probe, subpath and browser-autosave-restore specs then fail, by design).
Suites: pytest 1439 (6 env failures: 5 `sounddevice`, 1 websockets-17
logging test that fails at HEAD too), vitest 1257/1, check 0/0, Playwright
preview 73 + served 93 (all failures accounted), mkdocs --strict clean.
CI rebuilds the engine wheel for Pages, so no local wheel rebuild needed.

As of 2026-10-16, later (Mac): **the 2.7.0 cut moved AGAIN, to
`35ae762` (release: v2.7.0 gains Session.apply_settings...) — still
unreleased, version unchanged (Tore's call); tag `v2.7.0` THERE.** New
this round, for the 3C6 notebook (which keeps one `dvma.launch` open all
lab): **`Session.apply_settings(settings=None, *, window=_UNSET,
tf_averaging=_UNSET)`** pushes a whole `/config` document to every open
tab over `/ws` (`apply_settings` frame → `settings_applied` answer;
`BridgeServer.apply_settings`, `_Connection.offer_settings`), replaces
`/config`, refuses while a capture logs/arms (server sees `_log_task`) or
a Nonlin run is between captures (the tab answers ok:false), prints
`logger settings: ... (applied in N app tab)`. `launch` takes the same
two keywords; a `--settings` file the same as `analysis_window` /
`tf_averaging`. `mapServeConfig`: a present null CLEARS (null
`pretrig_samples` disarms), absent leaves; number parsing no longer reads
null/"" as 0 (a cleared threshold would have become 0). Capture defaults
(window/averaging) apply to captures and to loaded sets with no recorded
`ui.analysis`; the app now ALWAYS stamps freq+tf settings on save so a
saved file reopens exactly as saved. **Across-sets TF averages only the
sets whose own averaging is 'across'** (it took every compatible set —
a loaded noise file would have joined a hammer ensemble); Calc TF on all
then computes the others per set. Also: `MySettings(pretrig_threshold=
None)` default = 5 % of `input_vmax()` via `options.pretrig_level`
(Python matches the app, 0.25 V on ±5 V NI); `_port_is_live` sends a GET
and serve hands websockets a logger that reports malformed handshakes at
DEBUG (no red traceback on a second launch, or from a launcher's HEAD
probe). A boot race was found and fixed: a push landing mid-boot was
undone by the prefill's stale `/config` (tab keeps `latestPushedDoc`;
deterministic e2e intercepts the 2nd `/config` fetch). Suites: pytest
1450/7, vitest 1246/1, check 0/0, Playwright 95/27 + BRIDGE_E2E 30/30
(new `e2e/notebook-settings.spec.ts`, port 8769), mkdocs --strict clean.
`dist/` rebuilt (`index-ZrS5bZpt.js`), verify_release both traps, twine
check, clean-venv smoke incl. apply_settings and the `/engine` greeting
2.7.0; `dist/RELEASE_NOTES_2.7.0.md` regenerated from the CHANGELOG.
Follow-ups in TODO.md (served mapping skips VmaxSC/gain/lpf; monitor not
restarted on a settings change).

As of 2026-10-16 (Mac): **the 2.7.0 cut moved again, to `b0eb40a`
(feat(webui): open on Setup) — the version is unchanged because 2.7.0 was
never uploaded (Tore's call); tag `v2.7.0` THERE, not at the `deps:`
commit.** The app now opens on the Setup stage (Time when there is no
live input; a load from Setup/Live jumps to the data). Opening on Setup
exposed a boot race, fixed in `7091dd2`: SetupCard enumerates on mount
while the Web Audio provider is still active, and that late scan
overwrote the bridge's device list (and would enable the live stages for
a dead bridge); `refreshDevices` now drops a scan whose provider was
swapped out. The BRIDGE_E2E specs caught it — the 2.7.0 cut had skipped
them. `dist/` rebuilt after `npm ci` (bundle `index-CpeH-Kuu.js`),
`verify_release.py 2.7.0` passes both traps, `twine check` passes, a
clean-venv install opens on Setup with the bridge's devices and greets
`{v:1, pydvma:'2.7.0', journal:true}`; `dist/RELEASE_NOTES_2.7.0.md`
carries the new CHANGELOG line. Suites: vitest 1229/1, check 0/0,
Playwright 94 + fit.spec alone (load-sensitive, as below) and BRIDGE_E2E
26/26 — bla.spec's bridge half on `BLA_BRIDGE_PORT=8769`, because a
stray `python3 -m http.server 8765` (not this session's) held 8765 and
the spec's `waitForPort` happily accepts any listener.

As of 2026-10-14, later (Mac): **v2.7.0 is CUT and pushed; the twine
upload is Tore's, then tag `v2.7.0` at the cut commit (superseded above:
now `b0eb40a`) and publish the
GitHub release from `dist/RELEASE_NOTES_2.7.0.md` (Zenodo auto-archives)
— tag/release AFTER the upload.** MINOR, not the patch Tore first asked
for: Unreleased already held the incompatible CSV/MATLAB export change
(2.6 files cannot be read back), which the CHANGELOG said needed at least
minor; Tore chose 2.7.0. Five sites bumped; the docs' example CSV header
said "Written by pydvma 2.6.0" for a format 2.6.0 cannot write, now
2.7.0. Built on the Mac in the documented order (vendor:wheels →
stage_webui → build --sdist --wheel); `scripts/verify_release.py 2.7.0`
passes both traps (embedded `pydvma-2.7.0` engine wheel referenced by the
bundled `index-CQa-ky-m.js`; 25 `pydvma/*.py` byte-identical); `twine
check` passes; a CLEAN venv install (imported with `-I` from outside the
repo — a plain `python -c` in the repo root picks up the checkout instead)
served its own embedded UI with the `/engine` greeting
`{v:1, pydvma:'2.7.0', journal:true}`. Suites at the cut: pytest
1423/7 skipped, vitest 1227/1, check 0/0, mkdocs --strict clean,
Playwright 95 passed / 23 skipped (BRIDGE_E2E) incl. @engine — run ALONE:
under a concurrent full pytest two @engine specs (fit, damping narrow)
timed out and passed alone, the known load sensitivity. Trap 3 (re-check
the DOWNLOADED wheel) is still to do after the upload. **Before the
upload, all seven open Dependabot alerts were cleared** (lockfile only,
package.json untouched — pinned via temporary `overrides`, then removed,
which npm keeps since the versions satisfy the parents' ranges):
dompurify 3.4.13 → 3.4.16 (runtime, in jspdf; app never calls it; 3.4.17
skipped as two days old), devalue 5.9.2 → 5.9.3 and source-map-js 1.2.1 →
1.2.2 (dev only). Lockfile integrity matches the registry; `npm audit` 0;
the rebuilt bundle differs from the first 2.7.0 build ONLY in the
dompurify chunk's content (other chunks only renamed references,
checked with hashes normalised), so the fat wheel was rebuilt.
NB this Mac's `node_modules` had drifted from the lockfile (devalue
5.8.1 installed vs 5.9.2 locked) — `npm ci` before a release build.

As of 2026-10-14 (Mac): **transfer-function calibration in the web app**
(Tore-approved in-chat design; for the 3C6 notebook update, whose cal
step measures a mass on a spring: |a/F| = 1/m calibrates the TF with
neither sensor known). A per-set `TfCal` (`lib/model/calibration.ts`:
factor + unit as num/den per TF line, keyed to the TF's `chIn`) REPLACES
`cal[out]/cal[in]` in the TF view, modal fit, Best Match and the saved
TfData; time/FFT/PSD/CSD stay on the channel factors. Calibrate dialog
gains a "Transfer function" section (blank = follow channels, ↺ resets;
a TF-only set shows only that section and edits its own stored factors).
Persisted in ui `tf_cal` AND the saved TfData's own
`channel_cal_factors`/`units` (python's storage); on load a linked
TfData whose factor differs from the channel ratio OUTRANKS ui state, so
a notebook `tf_data_list.set_calibration_factor` is honoured (it was
silently ignored before); adopted TfData items are re-synced on every
serialization (`syncStoredTfCal` in `stampUiState`). **Best Match now
writes TF factors, never channel factors** (Tore's call), aimed at the
reference AS DISPLAYED (`refFactor × f`; the old `refCal` used the
reference's output-channel factor, wrong when its input was calibrated)
and copying the reference's unit. Python: `set_calibration_factor(...,
units=)` (string or (num, den) pair). Also: CAL_UNITS gains m, m/s; the
app's saved TF units are bracketed like python's; an orphan TF labels its
axis from its own unit; a subset fit's pseudo-set gets per-line TF units
(it got mis-indexed channel units). Follow-ups in TODO.md
("Transfer-function calibration follow-ups"). Suites: pytest 1423/7
skipped, vitest 1227/1,
check 0/0, Playwright 95/23 skipped (BRIDGE_E2E) incl. @engine, mkdocs
--strict clean; engine wheel rebuilt (same 2.6.0 name, 25 `pydvma/*.py`
byte-identical). No version bump (CHANGELOG `## Unreleased`).

As of 2026-10-06, later (Mac): **CSV and MATLAB exports are lossless
and load back** (spec + plan `dev/plans/2026-10-06-lossless-export-*`,
Tore-approved). `container.dataset_manifest` / `dataset_from_manifest`
split the manifest from the zip (.dvma bytes byte-identical, checked
against HEAD's code); `pydvma/_exchange.py` lays that manifest + every
array out as `pydvma-csv 1` (one `# manifest:` line, a readable table
per item, floats as shortest round-trip `repr`) and `pydvma-mat 1`
(`pydvma_items` structs + `pydvma_manifest` JSON; the `*_all` matrices
are GONE, Tore's call). `load_data` reads both; pydvma 2.6's exports are
refused with the reason. Web app: Export CSV / Matlab build Save's
document (`App.buildDocument`, shared with Save, incl. the sonogram
question and the journal post) and the engine's `dvma_to_csv` /
`dvma_to_mat` write it; Load Data sends every `.mat`/`.csv` to
`file_to_dvma` (python's `load_data`), replacing `mat_to_dvma`,
`vibration_csv_to_dvma` and `export_mat`; the TS CSV writer and its
`fmtCalFactor` twin are deleted. Also this day: Vibration Apps format 2
(time data → linked TimeData; Gxx/Gyy → CrossSpecData; one card per
measurement via a shared `id_link`), the loaded-CrossSpecData CSD view
fix, and the joint modal fit fitting every set on its own axis
(subagent, `e77de56`). NO version bump (CHANGELOG `## Unreleased`, which
says the next release must be at least minor). Open for Tore: the
shared-vs-per-set poles fit mode (TODO, design wanted), H2/H_power,
minimum phase.

As of 2026-10-06 (Mac): **the Vibration Apps' transfer-function CSV
imports** (3C6 Transfer function app, format `vibration-apps-tf-csv 1`;
the spec came from the vibration_apps session as
`dev/2026-10-06-vibration-apps-csv-import.md`, which that session kept
updating mid-round). `file.import_from_vibration_apps_csv`, `load_data`
sniffing the first line, and the webui's Load Data via the engine op
`vibration_csv_to_dvma` (one Python parser for both; engine wheel
rebuilt, same 2.6.0 name). Tore's calls: **H1 only** (H2 and the app's
newer `H_power` are TODO decisions, and the import must change when
they land); one-frame coherence None; app keys + notes in
`source_settings['vibration_apps']`; timestamp kept tz-aware UTC
(a naive local time would be UTC under pyodide). Found and only
TODO'd/docs-warned: **`modal_fit_all_channels` silently mis-indexes
sets on different frequency axes** (Python only; the app aligns), and
`export_to_csv` writes `(re+imj)` cells incl. the axis and crashes on
unequal set lengths. No version bump (CHANGELOG `## Unreleased`).

As of 2026-09-29, later (Mac): **v2.6.0 is CUT and pushed; the twine
upload is Tore's, then tag `v2.6.0` at the cut commit and publish the
GitHub release (Zenodo auto-archives) — tag/release AFTER the upload.**
Tore's decisions this round, all landed: (1) **no Qt at all** — the
file functions' no-filename dialog is gone; a missing filename is a
TypeError naming the function; `parent` stays as a deprecated no-op
(DeprecationWarning for a non-path value), drop it in 3.0 (TODO);
(2) **`window=None` is the default at every Python entry point** (three
wrappers defaulted to 'hann'); (3) **`signal_generator` warns**
(`OutputRescaledWarning`) when it scales to the output rail; (4) **the
synthetic data is physical**: the response is the analytic VELOCITY
impulse response (100 Hz, tau 0.1 s, modal constant 1000 /kg) convolved
with the force pulse, trapezoid first sample, so a 'vel' fit returns
fn 100.000, zeta 0.01592, an 1000 at 0.0 deg exactly (the old
exp·sin started 1 ms ahead of the pulse centre: +36 deg, 'dsp'-shaped).
Found and FIXED on the way, the serious one: **the bridge's
capture-integrity notices were `error` frames, and the web client fails
the waiting request on an error frame** — a capture with dropped
input/USB dropouts was reported "Recording failed" and its container,
arriving after, was handed to the NEXT capture (demonstrated in vitest:
second capture read the first's data). Live since round 12; the stall
notice was dropped entirely. Now a `warning` frame -> provider
`onWarning` sink -> acquire store -> pinned toast; the stimulus-rescale
warning rides the same path (and the Web Audio generator reports its
own scale-down via `generateStimulus().scaledTo`). The JW-export
round-trip gap is fixed too (its own session, 668f939/55cb72c), and so
is the Matlab export's float-edge grid (e03f9de, another session).
Suites at the cut (engine wheel 2.6.0, byte-identical): pytest 1346/7
skipped (test_acquisition_cancel's two-phase test failed once under
concurrent Playwright load, 3/3 alone — the known load sensitivity),
vitest 1207/1, check 0/0, Playwright WITH BRIDGE_E2E 112/112, mkdocs
--strict clean. Every `claude/*` branch and the old remote ones were deleted as
redundant (tips listed in the session; recoverable by SHA).

As of 2026-09-29 (Mac, four parallel sessions merged and PUSHED; no
version bump, all under CHANGELOG `## Unreleased`): **a docs review ran
every documented example, rewrote the docs to match today's behaviour,
and spun off three code fixes, all landed.** (1) The Python file
functions: a path passed positionally (`dvma.load_data('x.dvma')`) is
the filename, not the Qt dialog `parent` (`file._positional_filename`);
with no filename and no Qt the dialog path raises an ImportError saying
to pass `filename=`, and with Qt it now makes a QApplication first (a
Qt widget without one SIGABRTs the process, notebook kernel included —
measured); `import_from_matlab_jwlogger()` got the dialog, and refuses
pydvma's own export-only `.mat` (and any non-JW `.mat`) instead of
returning an EMPTY DataSet, which also covers the browser via
`engine.mat_to_dvma`; `DataSet.save_data(overwrite_without_prompt=)`;
`best_match` works with `freq_range=None` and a PlotData (`plot.ax`,
not the Qt-era `tfax`). NB whole-band `best_match` on the docs' noisy
example gives −0.69 instead of ~1, so the docs still recommend a clean
band. (2) `modal_fit_single_channel` works again and
`multiply_by_power_of_iw` no longer leaves NaN at 0 Hz. The merge found
the docs round calling the synthetic impulse a VELOCITY (from its `m/s`
label) while its shape `exp(-t/0.1)·sin(2π·100t)` is a DISPLACEMENT
impulse response: the fitted modal-constant phase is +35° for `'dsp'`
(= the 1 ms pulse-centre delay at 100 Hz) vs −53° for `'vel'`, so both
modal examples now use `'dsp'`. (3) The app's Export Matlab writes
`*_cal_factors`/`*_units` like Python's (TODO W4 is the follow-up).
Found in passing and NOT fixed: `export_to_matlab_jwlogger` output does
not import back (time-only has no `freq`, spectral no `tfun`) — TODO.
Suites on the merged tree: pytest 1283/7 skipped, vitest 1202/1, check
0/0 (190 files), Playwright 89 passed / 23 skipped (all
BRIDGE_E2E-gated; the `@engine` specs ran, incl. Export Matlab) against
a rebuilt engine wheel (24 `pydvma/*.py` byte-identical), mkdocs
--strict clean.
The engine wheel is gitignored, so `(cd webui && npm run
vendor:wheels)` is needed before the next release as always.

As of 2026-09-18 (remote Linux session, after the 2.5.0 release):
**the five calibration-round QUERIES are answered and built (Q1-Q5),
plus W1. NO version bump — Tore's steer is to accumulate until the
next one**, so the CHANGELOG has an `## Unreleased` section and the
five version sites are untouched. **Q1 became "do PSD properly"**: the
frequency stage now offers **FFT / Power / PSD / CSD**, where *Power*
is the power SPECTRUM (unit², the old button's actual quantity) and
*PSD* is a genuine DENSITY (unit²/Hz), both rendered from ONE
`calc_psd` via the new `CrossSpecData.enbw_hz` (= `fs·Σw²/(Σw)²`,
carried through the averaged path, the `.dvma` meta and the engine op
as `enbw`). So the rename and W1 shipped together, not apart as the
query proposed — the separation existed to stop a rename being
mistaken for a rescale, and two separately-named, separately-tested
modes answer that better than two releases would. The internal mode id
moved too (`'psd'` → `'power'`, `'density'` new) with
`migrateFreqMode` on load; **the density deliberately did NOT inherit
the `'psd'` id**, which would have silently changed what a saved file
shows. Q2 (volts axes) is judged from the STORED capture settings via
`calibration.capturedInVolts` (`device_driver=='nidaq'`, or `VmaxSC`
off 1.0 — the same rule as `serve._input_scale_fields`), NOT from live
acquisition state: a reopened file and a python-written one then
answer identically with nothing extra persisted. NB an uncalibrated NI
TF axis now reads `|H| (V/V)` where it read `|H|`, and the fit
pseudo-set had to start mirroring its source's units or a visible
recon line blanked the label. Q3 added a **full scale (for calibrated
volts)** field in Setup-full/levels, shown exactly when
`devices.calibration_status` says `uncalibrated`, wired to
`MySettings.VmaxSC` (a stated `input_gain_db` still wins — they are
never sent together), plus the Calibrate dialog's `FS / (unit)` label.
Q4 warns (toast, `info` + 12 s) on `setCalFactors` when that set has a
fit; Best Match passes `warnFit:false` per set and raises ONE for the
run, its Undo none. Q5's `analysis.wrap_unit` + the JS twin in
`lib/model/calibration.ts` (pinned by `UNIT_WRAP_VECTORS`) make a TF
store `(m/s2)/N`; **the query's "needs a read-side normalisation"
turned out unbuildable AND unnecessary** — `m/s2/N` cannot be split
back without guessing, and no display path reads a stored TF unit
string (the webui builds the ratio from the source channels; an orphan
TF shows none). Suites: pytest **1210 passed** with the same 5
pre-existing `sounddevice`-absent failures, vitest **1201/1 skipped**,
check **0/0 (190 files)**, mkdocs --strict clean, and the non-@engine
Playwright specs green incl. the CSV-header one (`export.spec.ts`) —
the file-format gate CLAUDE.md's own lesson demands. **The `@engine`
Playwright specs cannot run in this container, and the cause is now
pinned**: only the pyodide RUNTIME is vendored (`public/pyodide` has 7
files — `fetch-pyodide.sh` copies the runtime, not the package
wheels), so `loadPackage` goes to the CDN and every request dies
`net::ERR_TUNNEL_CONNECTION_FAILED` — `numpy-2.2.5`, `scipy-1.14.1`,
`libopenblas-0.3.26.zip` and `micropip-0.10.1` off
`cdn.jsdelivr.net/pyodide/v0.28.3/full/`, ending in `[engine] boot
failed: ModuleNotFoundError: No module named 'micropip'`. Pre-existing
and environmental, NOT a regression and nothing to do with the
rebuilt engine wheel; the browser-side `calc_psd`/`enbw` round trip is
therefore **unverified in a browser** and wants one run on the Mac. Engine wheel
rebuilt (same 2.5.0 name) and verified byte-identical across all 24
`pydvma/*.py`. Also landed: an opt-in `PW_CHROMIUM` override in
`playwright.config.ts` so this container's Chromium 1194 can run the
specs at all (unset elsewhere; CI keeps the pinned build). Three
commits, pushed. **Open: W2** (an ensemble 'across' TF displays with
the OWNER set's cal factors) **and W3** (no e2e for the Best Match
prompt) — TODO.md.

As of 2026-09-18 (remote Linux session, end): **v2.5.0 is CUT and
pushed; the build and the twine upload are Tore's, from the Mac.**
MINOR not patch — no API was removed and nothing must change to keep
working, but three user-visible outputs move: the CSV export gains a
`#`-commented header line, the MATLAB export gains `*_cal_factors` /
`*_units` keys, and calibrated cross-spectra and modal constants now
come out in different (correct) units; `pydvma.file` also gains
`format_cal_factor` + `CAL_FACTOR_FORMAT_VECTORS` as public names.
Five sites bumped (pyproject / datastructure.VERSION / CITATION.cff
version+date / ENGINE_WHEELS / CHANGELOG with the full 2.5.0 entry).
The MINOR-vs-patch call was genuinely borderline and Tore queried it:
nothing breaks either way, so 2.4.5 was defensible; 2.5.0 was chosen
because the CSV export gains a header LINE (a file-format change) and
`pydvma.file` gains public names. Kept at 2.5.0 once the tag and the
GitHub release were already public — changing then would have cost a
deleted public tag and release plus an un-unmintable Zenodo record, to
buy a distinction nobody downstream acts on.
**`scripts/verify_release.py <version>` now automates release traps 1
and 2** (embedded engine wheel, bundled JS reference, all 24
`pydvma/*.py` byte-identical across tree/engine/fat wheel, METADATA
version) — negative-tested, exit 1 with a named reason.
**Trap 2 verified here**: the rebuilt engine wheel is
`pydvma-2.5.0-py3-none-any.whl`, the bundled `index-Dp9RQWkc.js`
references that same filename, and all 24 `pydvma/*.py` inside it are
byte-identical to the tree. Suites at the cut: pytest 1204 passed with
the same 5 pre-existing `sounddevice`-absent failures, vitest 1178/1
skipped, check 0/0 (190 files), mkdocs --strict clean, and **CI green
on master** (webui + docs) at `e749e6c`. NB `dist/` and
`webui/public/pypi` are gitignored, so the Mac must run
`npm run vendor:wheels` FIRST, then `python scripts/stage_webui.py`,
then `python -m build --sdist --wheel` — the order in "Releasing"
below. **v2.5.0 IS RELEASED END TO END** (Tore built and uploaded from the
Mac, 2026-09-18). Verified here against the live index: PyPI's simple
index serves both `pydvma-2.5.0-py3-none-any.whl` and the sdist (the
`/pypi/pydvma/json` endpoint lagged on cache for a while — check
`/simple/` when in doubt), the tag `v2.5.0` is at the cut commit
`cca95a6`, and the GitHub release carries the full CHANGELOG body
(5894 chars). **Trap 3 re-checked on the DOWNLOADED wheel and it is
clean**: embedded `_webui/pypi/pydvma-2.5.0-py3-none-any.whl`, the
bundled `index-Dp9RQWkc.js` references that same filename, and all 24
`pydvma/*.py` are byte-identical to tag `v2.5.0` in BOTH the fat wheel
and the engine wheel inside it. A clean-venv install **from PyPI**
serves its own embedded UI (engine wheel fetched 200) with the
`/engine` greeting `{v:1, pydvma:'2.5.0', journal:true}`. NB the Mac
build produced the SAME bundle hash as the container build
(`index-Dp9RQWkc.js`), so the two environments agree. Lab install is
`pip install --upgrade "pydvma[serve,soundcard]"`.

It got there out of order and needed two repair passes, which is the
part worth remembering. The GitHub release was published BEFORE the
upload and with an EMPTY body, because: the paste block had `#`
comment lines that zsh mangled (`(NOT cf39d90 — …)` parses as glob
qualifiers; a `;` made zsh run `Zenodo auto-archives`), `dist/` was
empty so `twine upload dist/pydvma-2.5.0*` matched nothing and
silently did nothing, and `gh release create --notes-file` read a
CHANGELOG that was still pre-2.5.0 (fetched, not pulled) so it
accepted empty notes without complaint. All three are now fixed.
**Still worth eyeballing: the Zenodo record**, which auto-archived the
briefly-empty release — the archive itself is sound (it captures the
source at the tag) but its description may need editing there.

Lessons: **give Tore paste-safe command blocks — no `#` comments, no
em-dashes or parentheses inside them**, zsh executes what it cannot
parse. And **`twine upload <glob>` that matches nothing is a silent
no-op**, so always name the two files explicitly. NB this session ran
in a REMOTE LINUX CONTAINER, so `dist/` was not on Tore's machine — the
normal flow (2.4.2 precedent) is that the build happens on the machine
he is on and he just runs twine; the file-transfer + shasum step was an
artefact of this environment, not part of the process.

One CI lesson from this round, worth keeping: **the pre-push gate must
include the Playwright specs whenever a FILE FORMAT changes.** The CSV
layout is pinned in two places — vitest and `e2e/export.spec.ts` — and
running only vitest let a red build reach master (fixed in `e749e6c`,
CI green after). Also NB **this container's Chromium is v1194 while the
pinned `@playwright/test` wants 1228**, and `npx playwright install`
cannot reach the CDN through the proxy; run the specs against the
preinstalled browser by adding `executablePath` to
`playwright.config.ts`'s `launchOptions` temporarily (3 `files.spec.ts`
`.mat`-import specs fail under 1194 and are green in CI — not
regressions).

As of 2026-09-18 (remote Linux session, later): **the CALIBRATION
chain was reviewed end to end (ADC → save/export) and nine gaps are
fixed, committed and merged to master.** The architecture came out
sound — data stored in volts, calibration a non-destructive DISPLAY
multiplier, `channel_sensitivities`/`VmaxSC`/cal factors all defaulting
to 1, NI reading true volts via DAQmx, the three-state soundcard
honesty model (characterised / needs gain / uncalibrated) — so these
are gaps on top of a good design, not a rewrite. **Wrong numbers or
labels:** (1) **CSD applied NO cal** — it plots `|S_xy| =
sqrt(Cxy·Pxx_i·Pxx_j)`, which carries `unit_i·unit_j`, while its
comment still assumed the view showed coherence; now `×cal[i]·cal[j]`
with the pair unit on the axis, and **coherence stays cal-INVARIANT**
(the no-auto-power fallback and the TF coherence overlay both take no
factor — Tore's explicit steer, and now tested). (2) **the frequency
view's "PSD (unit²/Hz)" is a power SPECTRUM in unit²** —
`Pxy *= 1/(Σw)²` is scipy `scaling='spectrum'`; verified by a sine
peaking at A²/2 and by the ratio to `welch(scaling='density')` being
exactly the ENBW, and the floor measurably moves with Δf (2.29e-4 →
1.53e-3 as Δf goes 0.092 → 0.519 Hz). Axis now reads **"Power spectrum
(unit²)"**; the mode button keeps the familiar PSD name with a hover
note. The **Live scope's** PSD (`lib/audio/fft.ts`) IS a genuine
density and is untouched — two quantities, one three-letter name. (3)
**Best Match overwrote a physical calibration and kept the unit
label**; it now confirms first (`BestMatchConfirmDialog`, naming the
sets with a non-identity cal) and its toast carries an **Undo**
restoring the previous factors AND units. (4) **the modal fit read the
RAW TF**, so stored modal constants were V/V while the plot was in
engineering units — it now gets the same `cal[out]/cal[in]` ratio
(`fitCalRatios`), which ALSO closes a latent display mismatch (the fit
pseudo-set carries no calFactors, so a raw fit drew its recon at the
raw level over a calibrated line). fn/ζ/Q are scale-invariant,
unchanged. **Best Match deliberately still reads RAW** — its factors
are written back AS the calibration, so calibrated input would fold it
in twice. **Silent data loss:** (5) `export_to_matlab` (+ the jwlogger
twin) iterated `settings.channels`, which `use_output_as_ch0` never
bumps when it prepends the drive column, so a 3-column capture
exported 2 and **dropped the last measured channel**; (6)
`calculate_cross_spectra_averaged` sized Cxy from the same stale count
(Pxy (3,3,F) vs Cxy (2,2,F)); (7) `CrossSpecData` was the one class not
defaulting its cal factors to ones. **Honest exports:** (8) CSV and
Matlab stay RAW by design but now CARRY the calibration — CSV gains a
`#`-commented header with per-column `cal_factors`/`units` (np.loadtxt
and pandas skip it, numeric rows unchanged), Matlab gains
`time/freq/tf_cal_factors` + `_units`. The browser writes
**byte-identical** files: `file.format_cal_factor` and its JS twin
`fmtCalFactor` implement `%.12g` and are pinned by shared
known-answer vectors (14 in `CAL_FACTOR_FORMAT_VECTORS`, mirrored in
`tests/export/data.test.ts`) plus a 4009-value Python fuzz and a
full-file byte-compare, both run green this session. (9) **the coerced
NI AI RANGE was never read back** though fs is — DAQmx rounds
min_val/max_val UP to the nearest supported range (a 9234 is fixed at
±5 V and accepts any VmaxNI silently; a 6212 asked for ±1 V runs at
±2 V), so `settings.VmaxNI` could name a rail the hardware wasn't
using and BOTH the clip warning (0.95·VmaxNI) and the new live level
meters judged against it — false alarms only, never a missed clip,
since coercion is always upward. Now adopted from
`task.ai_channels[0].ai_max` (verified against nidaqmx 1.6.0: its own
docstring says it "returns the coerced maximum value"), and the
stream-reuse probe in `start_stream` now covers a coerced RANGE as well
as a coerced RATE so a repeat request still reuses the task instead of
repeating the ~2 s IEPE warmup. Suites: **pytest 1204 passed** with the
same 5 pre-existing `sounddevice`-absent failures as HEAD (4 in
`test_capture_rate`, 1 in `test_serve_protocol`), **vitest 1178/1
skipped**, **check 0/0 (190 files)**, **mkdocs --strict clean**. Docs
updated (calibration.md gained "Calibration and the data exports" +
"Best match replaces the calibration"; analysis.md's stale "CSD
currently shows coherence / pair selector not shipped" admonition
replaced with what PSD and CSD actually plot; export.md warns that the
data exports are raw). **The follow-ups are in TODO.md under "Calibration round
follow-ups", split into QUERIES (Q1-Q5, decisions for Tore, each with
a recommendation — nothing to build until answered) and WORK (W1-W3,
scoped).** The queries: Q1 rename the `psd` mode (recommend renaming
the user-facing words only, keeping the internal id so nothing
persisted moves); Q2 let a genuine volts capture label its axis `(V)`
(recommend yes — the bridge already knows via `inputVmaxIsVolts`, it
just stops at the axis); Q3 where an uncalibrated soundcard's `VmaxSC`
gets entered, a SOUNDCARD-only gap; Q4 warn vs auto-refit when a
calibration changes under an existing modal fit (recommend warn); Q5
parenthesise stored TF unit strings (low priority). W1 is a genuine
density view, deliberately kept separate from Q1 — conflating a rename
with a rescale is how the mislabel happened.

As of 2026-09-18 (remote Linux session): **both open Dependabot
security advisories are cleared in `webui/package-lock.json` — dev
dependencies only, and the built bundle is byte-identical across the
bump.** (1) GHSA-82fw-gwwq-j7x9 / CVE-2026-84373, moderate,
`@vitest/mocker` redirect mocks skipped the dev server's fs allowlist
(arbitrary file read over the HMR socket) — vitest 4.1.9 → 4.1.11, the
same bump Dependabot raised as PR #12; the lockfile regenerated here is
**byte-identical** to that PR's, so merging this supersedes it. (2)
GHSA-9rgm-9g3h-6x36 / CVE-2026-81176, moderate, quadratic blow-up in
`devalue.parse` on malformed input — devalue 5.8.1 → 5.9.2, a
lockfile-only transitive bump under `svelte@5.56.4` (range `^5.8.1`),
which Dependabot had raised NO PR for. devalue is reached only through
`svelte/internal/server`, and this app is a client-side SPA with no
SSR, so it was unreachable as well as dev-only. All ten changed
packages were verified twice over: lockfile `integrity` vs the registry
metadata, and each downloaded tarball's own sha512 vs that hash.
`npm audit` 0 vulnerabilities, check 0/0 (189 files), vitest 1163/1
skipped, and all 16 files of `vite build` hash-identical before and
after. Python side clean too: `pip-audit` over the runtime deps and
`requirements-docs.txt` reports no known vulnerabilities. Still no
`.github/dependabot.yml`, still deliberate (see the 2026-08-03 entry).

As of 2026-09-14 (remote Linux session; Tore is on the Mac, which is
where the build and the twine upload happen): **the 2i2 coherence hunt
is CLOSED, two lab-feedback items are fixed, and v2.4.4 is bumped and
ready to cut.** Tore's cross-checks settle the coherence question with
no software fault and no fault in the interface — the same rig gave
good data on a Mac, in shorter captures on the lab PC, and through a
USB NI card on the lab PC; the lab PCs simply cannot sustain a long
high-rate stream. The USB NI path hits the same ceiling from the other
side, showing it as MISSING DATA rather than as noise, which is itself
the diagnostic worth keeping: **noise-shaped corruption points at USB
audio, hole-shaped corruption points at the host.** Written up as
section 5 of `dev/hardware-lessons-learnt.md`; the unit swap and the
`twoi2_loopback_check.py` discriminator are retired with it, and lab-PC
housekeeping (free C:, NI Device Monitor, McAfee exclusion, more RAM) is
what remains, plus characterising where the NI long/decimated/high-fs
ceiling actually sits. The two fixes: (1) **the live level meters read
an NI capture as permanently clipped** — the web logger judged peaks
against a hard-coded 1.0, right for a normalised soundcard stream and
wrong for an NI AI task delivering VOLTS over `±VmaxNI`, so 3 V on a
±5 V rail pegged every bar and latched CLIP. pydvma already owned the
right notion (`MySettings.input_vmax()`, the same rail
`acquisition.log_data` clip-checks against), so the bridge now reports
it: `serve._input_scale_fields` → `inputVmax` / `inputVmaxIsVolts` on
every `configured` reply → `ConfiguredInfo` → the acquire store's
`inputFullScale` → the monitor's clip threshold, LevelBars and Setup's
level check. Additive and guarded at both ends; Web Audio and an
uncalibrated jack keep the 1.0 assumption unchanged. (2) **the
frequency navigator could be scoped but not un-scoped** — the ⤢ head
button is now a toggle (lit ⤡ once scoped, clears and re-expands); the
ribbon double-click still works. Suites in this container: check 0/0,
vitest 1163/1 skipped, pytest 1192 passed with the SAME 5 failures as
at HEAD (all `sounddevice`-absent — 4 in `test_capture_rate`, 1 in
`test_serve_protocol`; verified by running HEAD in a worktree), the
freq-nav Playwright spec 5/5 against `/opt/pw-browsers/chromium`,
mkdocs --strict clean.

**v2.4.4 IS RELEASED to PyPI** (Tore built and uploaded from the Mac,
2026-09-14 13:36 UTC), and `v2.4.2` / `v2.4.3` / `v2.4.4` are now all
tagged at their cut commits (142e5c4, fb87401, 45494b0) and pushed —
the first two had shipped to PyPI untagged. Trap 3 re-checked on the
DOWNLOADED wheel and it is clean: embedded
`_webui/pypi/pydvma-2.4.4-py3-none-any.whl`, the bundled
`index-C28sMvCR.js` references that same filename, and all 24
`pydvma/*.py` are byte-identical to tag `v2.4.4` in BOTH the fat wheel
and the engine wheel inside it. A clean-venv install of the published
wheel serves its own embedded UI (engine wheel fetched 200) with the
`/engine` greeting `{v:1, pydvma:'2.4.4', journal:true}`. Lab install
is `pip install --upgrade "pydvma[serve,soundcard]"`.

~~**The one thing still outstanding: the GitHub RELEASES.**~~ **DONE** —
checked against the live API on 2026-09-18: v2.4.2, v2.4.3 and v2.4.4
were all published 2026-09-14 15:54 UTC, so Zenodo has archived them
and the concept DOI is current. Nothing is outstanding on the 2.4.x
release side.

As of 2026-09-10, late afternoon (still ON the 3C6 lab PC, which has NO
node — every web-UI change below is written blind and must go through
`npm run check` + vitest + the Playwright Clean-Impulse spec on the
Mac; Tore builds and uploads from there): **ROUND 15 — Tore's PCI-6220
feedback batch, eight items, all root-caused, Python side fixed and
tested (443/1 on the touched suites), web side written and flagged.**
Round doc `dev/2026-09-10-round15-lab-feedback.md`; file
`data/not-working-examples/pydvma_2026-09-10_1454.dvma`. The two real
bugs: (5) the NI recorder raised `trigger_detected` only on completion,
so impulse tests read "waiting for trigger" throughout and reported
timeout-or-triggered at random — now two-phase like the soundcard
(`trigger_detected` at the crossing, `capture_complete` from the
second-oldest-chunk check, slicing untouched; `_reset_trigger_state`
no longer invents `trigger_overshoot`, on which `log_data` now routes
the slicing); (6) `calculate_tf_averaged` had no ensemble
compatibility check and the app's 'across' ensemble swept in every
time-bearing set — the 6220's two coercions of "3 kHz" (3000.3 /
2999.88 Hz → 18002 / 18000 samples) plus a single-channel set made it
raise, the "coherence = 1" being stale single-frame lines; now
truncate-to-shortest, one channel count, fs to 0.1 %
(`TF_ENSEMBLE_FS_TOLERANCE`), refused by name, `n_samples` stamped;
app filters members and notes the rest (`tfEnsembleLeftOutMessage`).
Also: (7) x(iω) DC bin flattened plots via the −300 dB floor → `DB_FLOOR`
+ `dbY` lines ignored by `dataExtent`; (2)/(3) Setup-full: capture-rate
selects labelled strategy / hardware rate, the latter omitted without a
ladder, the Web-Audio "device" section bridge-gated; (4) Clean Impulse
gated on ≤ 25 % second-half energy (`lib/analysis/impulse.ts`,
`actions.impulseEnergyTail`, note when hidden, vitest added); (8)
window list 'none' first. The 14:46:46 "recording regardless" set had
the noise generator still on the trigger channel (physics, not a bug).
USB NI should be immune to the host-load problem (bulk transfers with
retry + a 10 s DAQmx buffer) — the PCI-6220 is clean at 50 kHz on this
same PC.

Earlier that day (back ON the 3C6 lab PC, Claude desktop app; clone
pulled to `0b66b3c` = the 2.4.3 cut + rounds 14b/14c; pydvma 2.4.3
installed in the USER site `%APPDATA%\Python\Python314\site-packages`,
which shadows the conda env's copy; 2i2 plugged in and streaming into
Tore's notebook session): **ROUND 14d — the app's half-frozen live view
is FIXED (`8a38d6a`), the recurring "endpoint opens but never delivers"
wedge is now recovered automatically (`e13bb9e`: `FIRST_SAMPLES_GRACE_S`
wait + WASAPI-exclusive cycle on the twin + reopen, `wedge_note`), and
the 2i2 corruption on this PC is REPRODUCED BY HOST LOAD: with the
commit charge at 22 of 24.5 GB and 4.5 % disk free, four processes
churning 100 MB arrays gave 12/14/480 zero-fill dropouts and +10–25 dB
on the accel floor, three runs out of three; disk load and playback
did not. Revised reading: host-side (this PC under memory pressure
servicing the USB audio stream late), which also explains every port
the same, the office unit clean elsewhere, "first test best", and the
wedge. Checklist in the round doc: free the disk, quiet the machine,
restart the kernel between batches, re-measure quiet; unit swap only if
still corrupt.** Earlier that day: the corruption was confirmed
present on every host API and every USB port of this PC. The live view: the bridge's monitor estimated new samples
from WALL-CLOCK time and re-shipped the newest stretch whenever the
device delivered late or in bursts — measured 11 % duplicated samples
on the installed 2.4.3 even with healthy delivery, a frozen right half
when the link stalled; the recorder ring itself was fine (polled
20×/s, every quarter updating). Now `osc_samples_seen` on both hardware
recorders + `serve._osc_snapshot` + exact-delta shipping +
`MONITOR_STALL_S` stall toast; 0 duplicates measured live; mock keeps
the wall-clock cursor; tests in the ring / NI-ring / serve suites.
Hardware today (30 s raw each): MME/WDM-KS/WASAPI all show the
common-cause signature (WDM-KS lag-0 ratio 3.3), MME also 33 short
zero-fill runs; the higher rig levels lift median coherence to 0.68
(NI 0.79). The MME loopback pair carries only 16-bit dither with
nothing playing, so the loopback discriminator needs playback — ask
whether the 2i2 outputs are wired before playing anything. Decisive
next test remains the unit swap; a cDAQ-free known-source run is one
re-cable away (generator teed into both inputs). Round doc section
"Round 14d". The fix can be hot-patched into the installed 2.4.3 by
copying `pydvma/serve.py` + `pydvma/streams.py` over the user-site
copies (no other `pydvma/*.py` differs from the cut) — Tore's call.
Test runner: `C:\Users\tb267\.pydvma-testvenv` (pytest is NOT in the
conda env); the scratchpad path is now short.

Previous (2026-09-04 evening, office Windows PC over RDP, cDAQ-9174 + the
office 2i2, **cDAQ ao0/ao1 wired into 2i2 inputs 1/2** through the
lab's BNC extensions; the ao0→ai0 loopback is currently NOT connected):
**ROUND 14b — a KNOWN source into the 2i2 is clean on this bench**, raw
and through pydvma alike: coherence 1.0000 every second for 5 min at
48 k and for 60 s decimated to 3 k, lag 0 (or the injected 9-sample
delay) in every second, L−R residual 66 dB down and Gaussian, zero
dropouts/overflows, 24-bit, full scale 2.435 V measured vs 2.452 V
profiled at 15 dB (`dev/twoi2_known_source_check.py`; addendum in the
round-14 doc). That exonerates pydvma's chain, the 2i2 model/driver
4.150 and — after Tore reconnected over RDP with audio redirection
OFF, which exposes the physical endpoints — **every Windows host API:
WASAPI shared (the lab's path, raw + pydvma), WASAPI exclusive, MME,
DirectSound and WDM-KS are all clean** (round 14c in the round doc).
The lab's remaining discriminators are **its USB port/cable/5 V and
its unit** (same 2i2 on another PC / another 2i2 on the lab PC). NB
the WASAPI shared open BLOCKED (unkillable) right after the endpoint
re-enumeration until one WASAPI-exclusive open+close un-wedged it —
the round-14 "no samples for ten minutes" from the other side; and
the 2i2's loopback pair stayed silent under PC playback here (render
endpoint / FC2 routing), so `dev/twoi2_loopback_check.py` is for the
lab PC. Bit depth per backend: WDM-KS + WASAPI shared 24-bit; WASAPI
exclusive / MME / DirectSound 16-bit. Two bugs
fixed on the way: `setup_output_NI_nidaqmx` wrote a non-contiguous
array (any 2-ch NI stimulus at a coerced rate failed — it SHIPPED in
2.4.2, which Tore had already uploaded and installed in the lab, so
**v2.4.3 is cut** with it plus the lab session's Default-device and
dropout fixes; twine upload from the Mac is Tore's, then tag `v2.4.3`
at the cut commit), and the webui's "set has only one channel"
(compute over "all" now skips TF-only sets: `timeBearing`). Checker
verdict recalibrated (peak ratio > 1.5). NB PortAudio RENUMBERS
devices inside a pydvma-importing process — an hour of this bench was
spent measuring the Realtek Stereo Mix as "the 2i2"; resolve by name.
Over RDP the 2i2's WDM-KS pin opens 2 channels only (float32/int32,
48 k); the loopback pins 3/4 need a console login. Suites: vitest
1152/1, check 0/0, pytest on the touched files green.

Previous (2026-09-04 late afternoon, ON the 3C6 lab PC, Claude desktop app,
clone at `C:\Users\tb267\pydvma`, conda env `pydvma` with 2.4.2
pip-installed — NOT the clone; 2i2 4th Gen + noise generator on input 1
+ accelerometer on input 2, driving the rig): **ROUND 14 — Tore's
same-afternoon report that 2i2 coherence is "really poor most of the
time, first test in a batch sometimes better, any fs; NI is better" —
is diagnosed as NOT an acquisition fault, with one real bug found and
fixed alongside. Uncommitted.** Round doc
`dev/2026-09-04-round14-2i2-lab-coherence.md`. Evidence: his three
`.dvma` files (`data/not-working-examples/wetransfer_…/`, nine captures)
plus seven live captures here — zero PortAudio overflows in every one,
clean callback timing, and the coherence collapses exactly where the
ACCELEROMETER channel's broadband noise floor rises 10–15 dB (sustained
bursts of seconds, plus isolated 50 ms spikes) while the noise-source
channel in the same USB frames is flat. The same bursts appear in a raw
`sd.InputStream` capture with no pydvma in the loop. One stream, one
callback, one ring: nothing in software touches one channel only — the
noise enters upstream of the ADC on input 2 (accel / cable / connector /
IEPE supply / the 2i2's second preamp). Next-lab checks in the round doc
(swap the two inputs first). The bug: `dvma.launch()` with no settings
ran the bridge with `default_driver='mock'` while the UI's Default row
was labelled with the OS default input (the Focusrite) — his first two
captures that day ARE 100/200 Hz mock sines. Fixed: `--driver auto`
(new default for the CLI and `launch()`) resolves "Default" to the OS
default input soundcard on its recommended backend
(`serve.resolve_default_device`, `_preferred_twin`), else mock; the
reply's `deviceNote` and the launch banner say which. 8 new tests;
pytest serve+launch 193/0. NB on this PC: scratchpad paths are ~245
chars, so script names over ~10 chars hit MAX_PATH; the Focusrite
stopped delivering samples to every new stream for ~10 min while the
notebook session held it (a WASAPI-exclusive open+close un-wedged it);
two of five pydvma 3 kHz runs carried 0.1–0.2 s exact-zero stretches on
both channels that did not reproduce under raw-chunk tracing. **Later
the same evening (17:00–17:30):** Tore's own files closed two more
branches — his 15:54/15:55 **NI captures of the SAME charge-mode accel
+ charge amp are clean (0 noisy windows, coherence 0.77–0.81 every
second)** between noisy 2i2 runs, and after he **exchanged the two
physical cables** (17:04) the bursts stayed with the accel on 2i2
input 2 — accel, charge amp and cables all exonerated; remaining
suspects are the 2i2's input 2 and how the charge amp output is
presented to it (48 V phantom / Inst / Air) — the channel swap proper
decides (round-doc checklist). His 17:04 file also showed real
**dropouts**: 188 ms and hundreds of 2–34-frame stretches of exact
zeros on both channels = the Focusrite driver zero-filling lost USB
packets, invisible to PortAudio's overflow flag. Landed:
`acquisition.exact_zero_dropouts` + `LAST_CAPTURE_DROPOUTS` +
`DROPOUT_MIN_RUN`, log_data warning, serve toast, docs paragraph,
`tests/test_dropouts.py` (10) + a serve toast test; and
`dev/channel_noise_check.py`, the per-capture report that cracked the
round. pytest on dropouts+serve+acquisition-mock/guards 224/0. Test
runner on this PC: `C:\Users\tb267\.pydvma-testvenv` (pytest on top of
the conda env; the conda env has no pytest). **Evening revision (Tore
remote, 2i2 unplugged): the "analogue noise on input 2" reading was
WRONG in mechanism — it is frame-level corruption of BOTH channels in
the 2i2's digital path** (device / USB link / bus power), only visible
on the accel because that signal is 15 dB weaker in-band: residual
analysis (no distortion, no clipping, kurtosis 150–350 vs 3 clean,
one-sample steps 20× the clean capture), the drive channel's own >5 kHz
floor 9–13 dB above the clean set, the biggest spikes of both channels
in the SAME frames without filter ringing, and the decisive
`common_cause_test` (>6 kHz envelope correlation at lag 0: 0.63 in every
bad capture incl. my raw-sounddevice controls, 0.19 clean, ~0.01 off
lag; now in `dev/channel_noise_check.py`). Tore's extra facts:
charge-mode accel → charge amp → BNC termination → BNC extension → 2i2
per channel (NI has no extensions); the extensions were what he
exchanged; Safe/Inst/Air off. Next: USB port/cable first, then the
loopback-channel discriminator and another computer — checklist in the
round doc. All four earlier commits are PUSHED (0c1df14, 773aa36,
11dcc4a, 8b8e249); this revision is a fifth commit.

Previous (2026-09-04, office Windows PC, cDAQ-9174 on the bench, no
soundcard work): **ROUND 13 — Tore's cDAQ lab round on v2.4.1 — is
root-caused, fixed, hardware-verified, COMMITTED, PUSHED and CUT as
v2.4.2 — the twine upload is Tore's, from the Mac.** His file (`data/not-working-examples/pydvma_2026-09-04_1057.dvma`,
5 ch, 12.8 kHz / 8533 Hz, 10–60 s) showed 30 s of leading zeros, a
22.5 s "silent gap with drifting voltages", coherence as a lobed
comb, and every drive stopping early. Two causes, both reproduced
live with an instrumented callback (`dev/ni_drop_check.py`): (1) the
**NI recorder still shifted its whole stored buffer per chunk** (the
round-12 fix was soundcard-only; "NI immune" was wrong) — 30 MB per
7.8 ms chunk at the lab geometry, 99 % of budget on this desktop, over
budget on a laptop; and **DAQmx does not stop on overflow**: it
overwrites unread samples, keeps the task running and fails ~45 % of
reads with -200279, so the buffer held a time-compressed history (the
"gap" is the pre-/post-stimulus quiet spliced in; the shaker WAS
driving). Now: NI ring buffers (copy-returning properties, no
setter), -200279 counted into `input_overflows` → the existing
integrity toast fires on NI, 10 s DAQmx headroom, frozen
`_open_signature` for reuse. (2) **`output_fs` defaults to the
REQUESTED fs**, which the 9260 coerces (12500→12800, 8000→8533): the
stimulus played fast and stopped early to the sample — now resampled
onto the AO's real rate in `setup_output_NI_nidaqmx`. UX: duration is
typed+picked (`setup-duration`/`-pick`), output duration has a
"match capture" switch (default on), "FS" → "full scale", and a
bridged capture's FULL settings now survive into the saved set and
its materialised FFT/TF (`BridgeRecordingMeta.settings`). Round doc
`dev/2026-09-04-round13-cdaq-lab-feedback.md` (forensics table,
before/after bench table, next-lab checklist). Suites: pytest
1182/13 + 1 load-sensitive soundcard test (TODO'd; passes alone),
hardware 17/4 incl. two new tests, `bridge_hw_check` 42/42, vitest
1148/1, check 0/0, Playwright bridge 7/7 + derived-save/session-journal
8/8, mkdocs --strict clean. **v2.4.2 cut** (five-site bump; engine
wheel reborn as 2.4.2; UI staged; sdist + fat wheel built on the PC
and proven — embedded 2.4.2 engine wheel referenced by the bundled
`index-*.js`, all 24 `pydvma/*.py` byte-identical across tree / engine
wheel / fat wheel, a CLEAN venv install serving its own UI with the
capabilities + `/engine` greetings both reporting 2.4.2). `dist/` is
gitignored, so the Mac rebuilt its own artifacts (2026-09-04, Mac
session): `npm run vendor:wheels` FIRST — the one-liner previously
written here skipped it, and this Mac's gitignored `webui/public/pypi`
still held the 2.4.1 engine wheel, so staging as written would have
shipped trap 2 — then `python scripts/stage_webui.py`, then `python -m
build --sdist --wheel`. PROVEN on the Mac build: embedded 2.4.2 engine
wheel referenced by the bundled `index-B2BLYNje.js`, all 24
`pydvma/*.py` byte-identical across tree / engine wheel / fat wheel,
`twine check` passed, CI green at HEAD, and a CLEAN venv install
served its own embedded UI with `/ws` capabilities + `/engine`
greeting both reporting 2.4.2. **Next: Tore's `twine upload
dist/pydvma-2.4.2*`** from the Mac, then tag `v2.4.2` at the cut
commit `142e5c4` (the commits after it are docs-only: CLAUDE.md + the round doc) and publish
the GitHub release (Zenodo auto-archives), then re-check trap 3 on
the DOWNLOADED wheel. NB:
killing a spawned serve with a PowerShell `CommandLine -like
'*pydvma.serve*'` filter also kills the bash shell that launched it
(its own command line matches) — filter on `Name -eq 'python.exe'`.

Previous (2026-08-20, office Windows PC, 2i2 + Rigol DG1022Z on the
bench, over RDP): **ROUND 12 — Tore's same-morning lab report that the 2i2
was unusable — is root-caused, fixed, live-verified on real hardware,
and committed (NOT pushed).** The two acquisition bugs were: (1)
**coherence collapse** — `Recorder.callback` shifted the WHOLE stored
buffer per chunk (23 MB memmove vs a 2 ms budget at 48 kHz/chunk 100;
measured 3.4 ms), so PortAudio dropped input and every drop time-warped
the capture; worse for longer captures, intermittent at 3 kHz (33 ms
budget survives standalone, dies under the v2.4 serve journal's GIL
load — the "broke since v2.3" delta), NI thought immune (WRONG — see
round 13 above).
Fixed: both buffers are circular rings (O(chunk) callback;
`osc_time_data`/`stored_time_data` became copy-returning PROPERTIES —
zero via `zero_stored()`, assignment is a silent no-op), streams open
`latency='high'`, and dropped input is now COUNTED
(`Recorder.input_overflows` → `acquisition.LAST_CAPTURE_OVERFLOWS` →
a pinned "capture integrity" toast via a serve error frame). (2)
**zero-start** — every log rebuilt the stream and the 2-chunk settle
sleep lost to startup latency (172 zeros at 3 kHz exactly, reproduced
to the sample; 100–110 ms variable at 48 kHz), PLUS WDM-KS delivers a
burst of exact-zero PRIMING chunks a sample-count wait can't see
through. Fixed three ways: `start_stream` REUSES a live matching
soundcard stream (signature FROZEN at open — `_open_signature` — since
serve mutates the settings object the recorder may hold; the NI reuse
has the same latent aliasing, TODO'd), `log_data` tops the dwell up
until the ring truly holds the window (`_wait_for_buffer_fill`), and
the callback skips leading all-zero chunks bounded to ~1 s. Also
fixed: WDM-KS refuses sub-native rates with **-9994** (not -9997) —
`_is_unsupported_rate_error` now accepts it, so configure steps the
monitor up instead of dying; the fs dropdown (a Chromium datalist that
PREFIX-FILTERS by the typed text — ladder collapsed to one entry shown
twice) is now a typed input + arrow-only `<select>` (`setup-fs-pick`)
listing the full ladder unfiltered; and TF-view tray cards label rows
`ch_1/ch_0` + `ch_0 (ref)` via the legend's own `tfLineLabel`
(App threads `tfChInFor` through Tray). Evidence & verification: Rigol
sines phase-tracked (a drop = a phase step) — before: 5–11 events +
~1700 rad resid per 30 s capture; after: **0 events, 0 leading zeros,
~0.001 rad** across fresh/reused/3 kHz/48 kHz, plus a real spawned
serve with the ws monitor streaming through a 30 s log (clean), plus
Playwright against the built dist + real bridge for both webui fixes.
Round doc: `dev/2026-08-20-round12-2i2-lab-feedback.md`; reusable
harness `dev/soundcard_drop_check.py`. Suites: pytest 1163/14 (new
`tests/test_streams_ring.py`, 24 tests; serve gained -9994 + the
overflow-toast test), vitest 1145/1, check 0/0; engine wheel rebuilt
(same 2.4.0 name — remember `PYTHON=<anaconda>` or build-wheels.sh
hits the MS-Store python stub and my `| tail` masked its failure) and
verified byte-identical; webui dist rebuilt. NB this RDP session's
audio stack CHURNED mid-bench (enumeration reordered twice, WASAPI
endpoints vanished, probes went -9998) — deferred a
`select_capture_fs` probe fallback for ladder-less machines to
TODO.md rather than build against a moving target.

Same evening (after a PC restart): **v2.4.1 is CUT, committed and
PUSHED — the twine upload is Tore's, from the Mac.** Context: Tore
had already uploaded v2.4.0 to PyPI and the failing lab round ran
against that install, so these fixes NEED a release. The flaky
journal test I'd flagged got its own spawned session, whose fix is
reviewed and merged (`7917bbd`): the one-in-a-full-suite failure was
Defender/indexer transiently holding the spill file during
`os.replace` (measured 368/1000 replaces failing under load, zero
torn writes — the atomic design was sound), fixed with a bounded
retry ladder + an observable `SessionJournal.spill_failures` counter,
stress harness in `dev/journal_spill_stress.py`. Then the five-site
version bump (pyproject / datastructure / CITATION.cff / CHANGELOG —
full 2.4.1 entry — / ENGINE_WHEELS), engine wheel reborn as 2.4.1,
UI staged, sdist + fat wheel built on the PC and PROVEN: embedded
`_webui/pypi/` carries the 2.4.1 engine wheel, the bundled
`index-*.js` references it, all five changed `pydvma/*.py`
byte-identical in fat AND engine wheels, and a CLEAN venv install of
the fat wheel served its own embedded UI with the `/ws` engine
greeting `{v:1, pydvma:'2.4.1', journal:true}`. Suites at the cut:
pytest 1164/14, vitest 1145/1, check 0/0, mkdocs --strict clean.
**v2.4.1 is RELEASED end-to-end** — Tore rebuilt on the Mac and
uploaded the same evening. Re-verified 2026-09-03 against the live
index: PyPI serves the 2.4.1 wheel + sdist (2026-08-20 21:35 UTC,
`latest`), `v2.4.0` and `v2.4.1` are both tagged at their cut
commits (16ec307, df93286) and pushed, and the GitHub release
"v2.4.1 — soundcard capture-integrity fixes" is published (so
Zenodo has archived it); webui + docs CI green on the release
commit. The PUBLISHED fat wheel passes both release traps —
embedded `_webui/pypi/pydvma-2.4.1-py3-none-any.whl`, the bundled
`index-*.js` references that same filename, and all 24
`pydvma/*.py` byte-identical to tag `v2.4.1`. Lab install is
`pip install --upgrade "pydvma[serve,soundcard]"`. **Nothing is
pending on the release side. Next: Tore's lab re-verification**
(round-12 checklist in TODO.md) alongside the two still-unticked
next-lab-visit checklists from stages 3–4 and the derived-data round.

Previous (2026-08-19, Mac session, second half): **the derived-data save
round is LANDED on top of stages 3–4 — committed locally, NOT pushed
(Tore hasn't asked), full suite gate green, and NEITHER round is
live-verified yet.** Save Dataset now materialises the app's computed
**FFT and TF** into the `.dvma` as real `FreqData`/`TfData` items
(coherence included, `id_link`ed to their measurement,
replace-by-lineage so re-saves are idempotent) — Tore's "data with its
processing". Every stamped item carries `source_settings` plus a
**`source_signature`**: an FNV-1a-64 hash of the SOURCE samples + rate,
written once in `pydvma/_signature.py` and mirrored in
`webui/src/lib/codec/signature.ts`, pinned by eleven shared
known-answer vectors and a checked-in JS prototype
(`dev/prototypes/signature_prototype.mjs`). A file whose time data
changed after stamping loads with a **⚠ source changed** tray badge and
click-to-rederive — never a silent recompute, never silent trust.
Sonograms are stored only behind an explicit save-time prompt (Tore's
design: only when computed this session, This channel / All channels /
Don't include, not re-asked while the stored one is fresh; "This
channel" costs ONE channel, not all — a 4× bug caught in review, 20.54 s
→ 4.91 s on the 30 s × 51.2 kHz × 4 ch CWT bench, and the file goes
47.8 → 138.7 MB if you include all four). **Choose sets…** turns
Save/Export Matlab/Export CSV into all-by-default split buttons with a
per-measurement subset picker, and Python got the parity
(`DataSet.subset`, `save_data(sets=…)`). Save also POSTS the full live
document to the serve journal itself (`journalPost` in App's `onsave`) —
materialisation deliberately emits no store change, so without that post
the server kept the pre-Save session; thereafter the items are ordinary
document items and ride autosaves like any other. Between them that
closes the "restore brings back DATA only" limitation stages 3–4 left
open: a restore, and `session.data` in a notebook, now carry the saved
analysis. Round doc:
`dev/2026-08-19-derived-data-save-round.md` (what landed per task, the
measured cost tables, seven deviations, and the review-loop finds — the
signature originally hashed ONE CHANNEL of a multi-channel record;
ensemble-TF provenance deferred; remove/undo orphaning materialised
items; metaRaw merge-not-replace; the bridge capture that never carried
its server `unique_id`, duplicating on restore and MASKED by a too-weak
e2e assertion; the picker keeping ticks across split-button targets; the
sono cube preflight; a dead Escape handler — plus the FINAL whole-round
review's three: Save never posted the materialised items to the journal
at all; derived items (and the modal fit) carried no `unique_id`, so a
notebook pull→push duplicated them every time; and the 192 MiB journal
guard failed silently). Suites at close: pytest
**1117/6**, vitest **1145/1**, check **0/0** (188 files), Playwright
**69/23skip** + @engine **19/19** + BRIDGE_E2E **26/26** (five
specs, ports 8763–8768), mkdocs --strict clean; engine
wheel rebuilt FIVE times this round (twice in Task 5b, once at
close-out because Task 6 touched `datastructure.py`/`file.py`, twice more
for the final review and its re-verification — all ship in the wheel),
all **24** `pydvma/*.py` byte-identical to the tree.
Still deferred, in TODO.md: ensemble-TF and CSD materialisation,
provenance-dialect normalisation (app camelCase vs Python snake_case),
pre-round files whose derived items still have no id (so a repeated
notebook push duplicates those), `dvma.attach(url)`. The journal
sink-overflow toast is DONE, landed in this round's final review.
Everything is PUSHED, and **v2.4.0 is CUT and pushed** (five version
sites bumped; engine wheel reborn as 2.4.0 and re-verified through
@engine + engine-native; UI staged; sdist + fat wheel built and proven
from a CLEAN venv — `dvma.launch` from the installed wheel served the
embedded UI referencing its own 2.4.0 engine wheel, /engine greeting
`{v:1, pydvma:'2.4.0', journal:true}`). **Next: Tore's twine upload to
PyPI** (`twine upload dist/pydvma-2.4.0*`), then his live verification
on the lab PC via BOTH rounds' next-lab-visit checklists; the GitHub
release + tag stay HELD until after the PyPI upload per the v2.3.0
precedent (Zenodo auto-archives on release — no DOI for a
not-yet-installable version).

Previous (2026-08-19, Mac session, overnight): **stages 3–4 of the
native-engine arc — the session journal and `dvma.launch` — are LANDED
and committed locally (NOT pushed; Tore hasn't asked), with the full
suite gate green but NO live verification yet.** `pydvma-serve` now
owns the session document: a `SessionJournal` (atomic spill, generation
counter, 256 MB pending-capture budget) fed by the app's debounced
autosave over new `/engine` journal ops AND by the serve log path
registering every capture **at birth**, so closing the tab inside the
autosave debounce still loses nothing; reopening offers the session
back, and a `kill -9`'d previous run is offered as a crash recovery
(liveness-probed, PK-gated, 7-day pruned, `--session-dir` injectable).
`dvma.launch(settings)` is the notebook front door replacing the removed
`dvma.Logger` — the whole serve stack on a daemon thread inside the
kernel, returning a `Session` with `.data` / `.push` (generation-checked,
smart-merged by `unique_id`) / `.close`; `container.save_bytes`/
`load_bytes` gave the journal, the capture path and `engine.py`'s import
ops **one shared writer**. Round doc:
`dev/2026-08-18-session-journal-round.md` (what landed, six honest
deviations from the plan, and the review-loop findings — non-atomic
spill, journal writes on the event loop, a destructive test suite
pruning REAL session files, a capture-loss window in push, e2e teardown
holes). A FINAL whole-arc review then caught three cross-task seams no
per-task review could see, all fixed before handover (`ff1baab`):
`Session.push` stripped webui-authored document state (channel labels,
ModalData fit-source keys — container now passes unknown manifest keys
through, making Python round-trips lossless); a >256 MiB autosave frame
would kill the /engine socket in a loop (sink guarded at 192 MiB,
falls back to local-only with a console warning — a one-shot toast is
TODO'd); and clears-pending had a capture-loss window (now id-matched:
a doc post clears only captures it actually contains, two-tab safe).
Suites at close: pytest **1033/6**, vitest **1069/1**, check
**0/0**, Playwright **69/19skip** + @engine **19/19** + BRIDGE_E2E
**22/22** (bridge+bla+engine-native+session-journal, ports
8763/8765/8766/8767), mkdocs --strict clean; engine wheel rebuilt
TWICE (still 2.3.0; second rebuild after `container.py` changed) and
verified byte-identical to the tree. Two known
limitations went to TODO.md: **restore brings back DATA, not computed
analysis views** (derived store sits outside the document — pre-existing,
newly user-visible, docs say so; **now CLOSED by the derived-data round
above**) and `dvma.attach(url)` for an externally started serve.
Its live-verification checklist (real 2i2 capture → close → reopen →
Restore; launch from a real Jupyter kernel; kill -9 recovery; two
concurrent serves; the Windows bridge-spec run) is **still unticked** and
should be run alongside the derived-data one.

Previous (2026-08-18 evening, Mac session, 2i2 + loopback cable back on
the bench): **the bridge soundcard-OUTPUT bug is FIXED and the
native-engine round's checklist is now fully ticked** (committed
locally, NOT pushed — Tore hasn't asked). Root cause of the
zeroed-capture half was confirmed ENVIRONMENTAL with raw sounddevice —
the running input stream's callback now stops permanently the moment a
second stream opens on the same device (PaMacCore err=-50; worked
2026-08-10, broken by 2026-08-17 — tracks the Focusrite Control 2
install 10 Aug + self-update 12 Aug, Tore-confirmed, likely flashed
2i2 firmware: no OS update/reboot in the window, persists with FC2
quit) — so the fix is structural:
an unset soundcard output now follows the capture device whenever it
can play (options.py; mic-only inputs keep the default-output
fallback), and a same-device capture+stimulus runs as ONE full-duplex
`sd.Stream` (Recorder.init_stream opens duplex when
`output_shares_input_clock`; `setup_output_soundcard` returns an
adapter that plays through the capture stream's own output side, and
refuses actionably if the live stream is input-only). Bonus: bridge
cancel now stops a soundcard stimulus MID-PLAY — the adapter's wait
polls the cancel event (a release-once call raced a cancel arriving
before the stimulus was queued; measured 1.91 s → 0.49 s over /ws).
Evidence: 20 mocked-sd unit tests (`tests/test_soundcard_duplex_output.py`),
direct live 6/6 (BlackHole pinned "nothing at the system default"),
/ws live 10/10, BLA identity G ≡ 1 to 4e-17 through the duplex stream.
Also closed: the "2i2 cable −27 dB" mystery was just the output volume
knob (−3 dB at full). NB the device indices REORDERED mid-session when
an iPhone continuity mic left (2i2 1→0) — name-based re-resolution
absorbed it on the bridge; pin bench scripts by name. Suites: pytest
907/6, mkdocs --strict green (webui untouched). (That session closed by
drafting the stages 3–4 plan,
`dev/plans/2026-08-18-session-journal-launch-plan.md`, which Tore
approved and which is now implemented — see the top block.)

Earlier (2026-08-18, Windows PC session, via RDP): **the native-engine
arc is verified on the PC too, and everything is PUSHED.** The
round-doc checklist's four PC items are all ticked live against the
cDAQ-9174 (native-engine default flip on Windows; a real 4-ch NI
capture FFT/TF'd through `/engine`; a 30 s × 51.2 kHz CWT damping fit
whose 6.34 GiB image sails through the 8 GiB native ceiling with the
sizing error firing correctly at 64 voices; Stop mid-CWT killing the
worker subprocess within seconds) — only the soundcard-output item
remains, blocked on its fix landing (and RDP has no audio endpoints).
Suites on the PC: pytest 927/18 with hardware live, vitest 1030/1,
check 0/0, Playwright 69 + @engine 19/19 + BRIDGE_E2E 18/18 (first
Windows run of the spawned engine host), bridge_hw_check 58/58,
mkdocs --strict green. **One real bug found and fixed (`8cc9f48`)**:
serve restored the post-capture stream rate AFTER `log_result`, a
race only real NI hardware loses (refusal or DAQmx property-conflict
on a prompt follow-up; regression-pinned mock-side). Two notes went
to TODO.md: the real-app-over-socket e2e coverage gap, and calc
completion parking in a HIDDEN page (rAF suspended — engine
round-trip completes, the action then waits for an animation frame;
bit this session's browser-pane automation, harmless for visible
tabs). Remember the gitignored-artifact trap when switching machines:
this PC still had a v2.0.0 engine wheel + July dist until rebuilt.

As of 2026-08-17 evening (Mac session): **the native compute engine —
stages 0–2 of `dev/plans/2026-08-17-native-engine-design.md` — is
landed, pushed, and live-verified on real
hardware.** When the app is opened through `pydvma-serve`, analysis now
runs in ordinary CPython on the serving machine over a new `/engine`
websocket (`pydvma.engine_host`: per-connection worker subprocess,
binary frame protocol) instead of the in-browser pyodide worker —
lifting the wasm32 CWT/sonogram memory ceiling from 0.75 GiB to 8 GiB,
running at full BLAS speed, and making Stop kill a subprocess in
milliseconds instead of rebooting the whole engine; the compute glue
itself moved into the package as `pydvma.engine`, shipped in the wheel
and shared verbatim by both hosts. It is the default whenever serve
detects itself served locally (`?enginehost=` overrides; the browser
engine is the automatic, silently-toasted fallback on any absence or
version mismatch) — Pages and JupyterLite are untouched, still pyodide,
still zero-install. Review passes across the arc caught and fixed real
bugs before anything shipped: non-finite scalars breaking the wire
JSON, a too-permissive frame-truncation guard, Stop not actually
observing a client-side close, a stranded `init()` orphaning worker
subprocesses on retry, and a genuine Playwright port collision (this
arc's own port pick for `engine-native.spec.ts` landed on 8765, already
owned by `bla.spec.ts`'s `BLA_BRIDGE_PORT` — moved to 8766, every
claimant now named in one comment). Live-verified this evening on this
Mac + a Scarlett 2i2 4th Gen (48 kHz, 4-ch bridge captures): served
with no `?enginehost=` param, the app resolved the native engine by
default (console-confirmed), and FFT/CWT-sonogram/TF-with-coherence all
ran correctly through the `/engine` socket end-to-end. That session also
found (and logged to TODO, NOT fixed — pre-existing, not from this arc)
a two-part bridge **soundcard OUTPUT** bug: an unset output device plays
the stimulus on the system default output instead of the capture
device, and an explicitly-matched output device zeroes the capture on
macOS (a second CoreAudio stream breaking the running input stream) —
likely fix is one duplex `sd.playrec`-style stream. Round doc:
`dev/2026-08-17-native-engine-round.md`. Suites at close: pytest 886/7,
vitest 1030/1, check 0/0, Playwright 69/15skip + @engine 19/19 +
BRIDGE_E2E 18/18, mkdocs --strict green; engine wheel rebuilt (still
2.3.0) and verified byte-identical to the tree. **Stages 3–4 — the
session journal (serve owns the session doc; tab-close/reopen restores
it) and `dvma.launch` (the notebook front door replacing the removed
`dvma.Logger`)** are the next arc and need their own fresh plan before
implementation starts (design §4.4–4.5 already sketches the shape).

As of 2026-08-12/13 (overnight Mac session): **ROUND 11 — the first
3c6 lab round's feedback — is fully fixed and committed LOCALLY (NOT
pushed; Tore hasn't asked).** Sixteen items, five real bugs, all
root-caused before any fix (`dev/2026-08-12-round11-3c6-lab-feedback.md`
+ `dev/plans/2026-08-12-round11-design.md`): the soundcard trigger was
broken THREE ways at once (Setup never armed + the group was gated on
machine-has-NI; threshold in volts vs a full-scale-era 0.05 default —
noise-fires on a 13.8 V-FS 2i2, armed by v2.3.0's own VmaxSC
auto-derivation; `trigger_detected` actually meant capture-COMPLETE,
so detection lagged stored_time and timeouts silently free-ran — the
recorder is now a two-phase state machine, sample-exact, NI untouched);
bridge cancel was dead four ways (now: background log task + cancel
event, `status/cancelled` INSTEAD of `log_result`); "CWT not working" =
CWT DAMPING blowing the fixed ~2 GB wasm32 ceiling (now: 768 MiB
preflight naming remedies, band→fit plumbing, w0-aware f_min, log-axis
default for CWT); and **"fs unsettable" + "TF axis ×10" were ONE bug** —
fs really was 10000 (docs-canonical prefill) and an off-ladder fs
rendered the Setup select BLANK (now a typed combo accepting "3k";
sub-native targets 500–5000 incl. 3c6's 3 kHz offered; stream restored
to configured rate after decimating logs; configure fs truthful). UX:
trigger essentials in Setup basic (unit-aware threshold defaulting to
5 % FS), Default device names itself (`default_input` capability), full
tier in titled sections, determinate progress bar + capture-relative
clock + unmissable armed-waiting banner, **sticky-auto axes** (Auto X/Y
restore null — they used to FREEZE the extent; new lines re-fit y;
unit switches drop y; auto-y fits the visible x-window), the **Nonlin
redesign** (linked Δf↔T, total-time headline, M×n_exc progress grid,
replace-vs-keep-both with Undo, `resp ch N` labels, σ key), and
**in-engine progress + Stop** for long CWT calcs (worker posts frames;
Stop = terminate + reboot — SharedArrayBuffer needs COOP/COEP that
Pages won't send). **3c6 envelope pinned as regression floor**: 3 kHz /
30 s / 2 ch (+ 6 s damping) — Tore's stated lab usage; NB auto
oversample captures 3 kHz lpf logs at 8 k on real delta-sigma cards
('lowest'), 48 k needs `oversample='highest'`, delivered rate 3000
either way. Suites: pytest 857/7, vitest 939/1, check 0/0, Playwright
83/9 + bridge e2e green (see round doc), mkdocs --strict green; engine
wheel rebuilt (same 2.3.0 name). **Next lab visit checklist** (live
re-verification of trigger/cancel/3 kHz/scope-restore/CWT) is in the
round doc. Ran as 7 parallel read-only investigations → 7 review-gated
implementation packages; NB two agents ran `git stash` in the shared
tree mid-session (recovered; prompts must forbid it — see auto-memory).
2i2 is Tore's TENTATIVE 3c6 pick (survey + TODO updated). v2.3.0 PyPI
upload + GitHub release remain Tore's (unchanged below).

Previous session (2026-08-12 late, Mac): **v2.3.0 is cut and pushed for
Tore's 3c6 lab round — PyPI upload is his (twine), and the GitHub
release is deliberately held until after it** so the Zenodo auto-archive
does not mint a DOI for a version that is not yet installable. Minor,
not patch: `pydvma.devices`, `list_available_devices()`,
`MySettings(device=...)` and `pydvma-serve --list-devices` are all new
public API. **The lab install is
`pip install "pydvma[serve,soundcard]"`** — the audio DAQ needs the
BRIDGE, because everything that turns the U24 XL into volts (profile →
`VmaxSC`, the macOS bit-depth/volume pins, the Windows endpoint-volume
pin, honest rate ladders) is Python-side; the browser-only Pages app
captures in FS units with a rate CoreAudio may lie about.

Cutting it surfaced two silent-failure traps, now written up under
"Releasing" below and worth reading before any future release: the fat
wheel had embedded a **v2.0.0-era UI** (staging step skipped — and it
boots fine, so nothing complains), and the documented `pydvma[serve]`
never installed `sounddevice`, with a missing backend vanishing from
`--list-devices` without a word. Docs corrected repo-wide. Verified by
installing the built wheel into a clean venv and driving the bundled UI
end-to-end, not from the editable checkout. Suites: pytest 705/7, check
0/0, vitest 810/1, mkdocs --strict green.

Earlier that day (Windows PC session): **the U24 XL is characterised on
Windows too, and the three platform gaps that round exposed are FIXED.**
Bench: `dev/2026-08-12-u24xl-windows-bench.md`; harness
`dev/u24xl_win_check.py` (18/18, source-free by design so it runs with
nothing plugged in; `--source-vpp` adds the absolute check). Measured
against a Rigol DG1022Z (3.000 Vpp, high-Z, confirmed on the
instrument): true full scale **1.9036 Vpk = +0.10 dB vs ESI's +4.7 dBu
spec**, implied clip 3.81 Vpp (bracketed by Tore's LED observation);
pydvma reads −0.114 dB at 1 kHz and −0.12 dB at 5 kHz. The Mac round's
Apple-1.000-Vrms assumption is now corroborated, not load-bearing. The
box is also **~16 dB quieter than the Mac could see** (open-channel
floor −96.1 dBFS, 20 Hz–20 kHz at 48 k — that −79 dBFS / 12.8 ENOB was
the Mac's headphone amp). Anti-alias tracks fs here too (5 kHz rejected
75 dB at fs = 8000). Windows exposes the SAME −40..+12 dB gain and it is
digital — SNR flat to 0.03 dB over 20 dB, the UNCONNECTED channel's
floor tracks the setting, and at 5 Vpp in, attenuating cannot un-clip
(crest 1.238 and THD −19.4 dB at every setting) but DOES hide the
clipping from the level meter. Landed: `pydvma/_win_audio.py` (raw
ctypes COM endpoint-volume pin, `_coreaudio`'s twin);
`native_input_rates` answers on Windows (`max_input_fs` 192000 → 48000,
and this propagates to the Setup fs dropdown); device identity is
**(name, host API)** via `streams.resolve_device_index`, lifted out of
`serve.py` so the Python/CLI paths get the bridge's protection —
`device_index` really does reorder on Windows (WDM-KS block moved, U24
XL 36 → 27, no hardware change). Suites: pytest 698/17, mkdocs --strict
green.

**The device/fs UX work then landed in the same session** —
`pydvma/devices.py`. `dvma.list_available_devices()` and
`pydvma-serve --list-devices` are the pre-choice step: one block per
PHYSICAL device (not one line per enumeration slot), backends ranked
with the recommended one marked, the hardware's rate ladder shown
separately from what each backend actually **delivers**, and an explicit
calibration status so an assumed voltage scale can never pass for a
known one — **CHARACTERISED** (in `_soundcard_specs`, `VmaxSC` derived,
readings are volts) / **NEEDS GAIN** (model known, analogue knob must be
stated) / **uncalibrated** (`VmaxSC=1.0` is a PLACEHOLDER, readings are
FS units, fix with `verify_input_scaling`). `MySettings(device='U24XL')`
selects by name and picks the backend for the requested fs — 48 kHz →
WDM-KS index 27, 8 kHz → WASAPI index 23 with the reason printed —
refusing to guess between two real devices, with one reported tie-break
(auxiliary S/PDIF and Stereo Mix endpoints lose to the analogue input,
judged on the endpoint ROLE before the bracket, never the model name:
the U24 XL's own name contains "SPDIF I/O"). Setup shows one row per
device with an "all backends" tick and the calibration line; verified
live. **Cross-OS portability**: `devices.resolve` falls back to the
`_soundcard_specs` PROFILE LABEL when the raw name misses, so
`device='ESI U24 XL'` resolves on Mac AND PC (the same box is `U24XL
with SPDIF I/O` to CoreAudio, `Line (U24XL with SPDIF I/O)` to
Windows, and a 2i2 is generic `Analogue 1 + 2 (Focusrite USB Audio)`
on Windows) — case/punctuation-insensitive, reported in the note,
tried only after a name miss. The input dropdown also stopped listing
playback-only endpoints: **38 rows → 11**.

Recommended default backend on Windows is **WDM-KS** (24-bit + honest
rates), NOT WASAPI (exclusive = full rate ladder but PortAudio
negotiates 16-bit; shared = 24-bit but locked to the control-panel
rate).

Suites at close: pytest 747/17, vitest 810/1, check 0/0, mkdocs
--strict green. Everything above is PUSHED to master.


As of 2026-08-11 (late evening, Mac session): **the ESI U24 XL is
characterised AND landed** — the survey's flagged Tore-action closed
same-day using the Mac jack as reference source (its line-level output
mode measured as 1.000 Vrms full-scale; wiring: jack → U24 L+R, still
connected). Bench (`dev/2026-08-11-u24xl-bench.md`): +4.7 dBu fixed
full scale confirmed to 0.07 dB, native 8k–48k ladder with fs-tracking
anti-alias (69–76 dB), ~12.8 ENOB wideband / ~15.3 at 8 kHz (floor
includes the Mac amp), clocks −0.3 ppm. Two macOS traps found and now
PINNED per-capture by `streams.Recorder` (restore-on-close, like the
clock): macOS parks the box at 16-bit AND resets that on every rate
change; the "input gain" is a hidden ±dB DIGITAL volume (vold write
silently fails — the setter bisects the volm scalar). Landed:
`esi_u24xl` PROFILES entry (first FIXED-GAIN profile), VmaxSC
auto-derivation with NO stated gain (`fixed_gain` flag through serve
caps to a gainless Setup UI), `dev/u24xl_hw_check.py` (13/13 live,
incl. ABSOLUTE volts at −0.00 dB with the volume deliberately
mis-set). Follow-ups queued in TODO.md: Windows enumeration name +
endpoint-volume equivalent, Rigol absolute check (needs a BNC→RCA/TS
cable), unplugged-input noise floor, output-side calibration, S/PDIF
self-test idea. Suites: pytest 619/3, vitest 807/1, check 0/0, mkdocs
--strict green; engine wheel rebuilt (same 2.2.0 name).

Next morning (2026-08-12): the survey doc grew four researched
sections (ESI family sweep → **planet 22c** found: £159 Dante
fixed-range 2i2o, "a real option of interest" per Tore — bench trial
= decision gate, incl. two-box cross-spectrum sync check; AoIP class
sweep — 22c is the class's value outlier, DVS £45/PC, Dante Via is
48k-locked, unverified free Linux route via AES67+PipeWire;
multichannel tier — Dante NEVER wins co-located, XR18/X32 stay the
answer, stacked 22c only for distributed/poolable; input-range
options — inline attenuator pads solve the U24's ±1.9 Vpk ceiling,
buy −20 dB PSG02973 not the −10 dB whose 312/422 network realises
only −5 dB into 10 kΩ). Survey conclusions + lineup rewritten current
(U24 characterised; 22c inserted second in the ladder). All pushed;
CI green.

Earlier (2026-08-11 evening): **v2.2.0 is RELEASED end-to-end** — PyPI
(2.0.0 → 2.2.0; 2.1.0 was tagged+GH-released but deliberately never
uploaded: its embedded UI still offered the since-refuted BLA
commanded-x), GitHub release, Zenodo auto-archive (concept DOI
10.5281/zenodo.21888383 in CITATION.cff; the GitHub–Zenodo toggle is ON
so every release self-archives), and Pages app+docs current. The BLA
branch AND the PC hardware round (`pc-bench-2026-08-11`) are both
merged: BLA verified live on NI (measured-x exact incl. at coerced
rates; **commanded-x REFUTED — AO start offset random per capture even
on a routed-clock 6212 — gate closed everywhere**), 9234 oversample
'lowest' confirmed (+3.0 dB), WASAPI answered (refuses wrong rates —
no Windows _coreaudio twin needed), 2i2 Windows profile fixed BUT its
render path is dead at the driver level (FC2/driver reinstall pending —
blocks the Windows loopback BLA check). Also landed:
`verify_input_scaling` + `RigolDG1022Z` (pydvma/verify.py; live
hardware run still pending — Rigol has no USB cable), the
audio-as-DAQ device survey with agreed lineup
(`dev/2026-08-11-audio-daq-device-survey.md`: ESI U24 XL → 2i2 → XR18),
and TODO.md consolidated into one list. JOSS is now unblocked (DOI
exists; paper is Tore's, in his OneDrive). Suites: pytest 594/3,
vitest 802/1, check 0/0, Playwright 87/9 + BRIDGE_E2E 96/96, mkdocs
--strict green.

Earlier (2026-08-10): the Schoukens BLA noise/nonlinearity-separation
feature was built COMPLETE on branch `worktree-schoukens-bla` (~25
commits; since merged, see above).
Design + plan: `dev/plans/2026-08-10-schoukens-bla-*`.
What shipped: a **Nonlin stage** (design→run→results card) that runs
M realisations × n_exc orthogonal experiments × P periods of seeded
random-phase multisine (defined in SAMPLES — coercion-proof; equal-A
lines, RMS level, hard peak guard, no fade), per-capture via
`acquire.record({outputOverride})` on ALL paths (bridge-NI, bridge-
soundcard, browser web-audio — no sample-sync needed because x is a
MEASURED channel and the common phase offset cancels in the solve;
commanded-x is analytic-from-seed and gated to non-chassis routed-clock
NI only), then `analysis.calculate_bla` (unified n×n solve, SISO =
n_exc=1, non-square n_resp×n_exc first-class) → one TfData per
excitation with `bla_sigma_nl`/`bla_sigma_n` (LINEAR-unit stds, plot
directly — no sqrt) + `.bla` run-spec meta; TF-view dashed σ overlay
(zero-floored bins → NaN gaps, NOT −300 dB — autofit protection),
verdict banding, `.dvma` round-trip incl. reload. Hard preflight:
output_fs==fs, lpf OFF (resample kills periodicity), pretrigger
auto-disarm, all-waveform peak sweep (crest varies per (m,e)), rail =
output_VmaxNI default 5 V not ao_vmax; enabled AO rows must be
ao0..ao(n−1) (buffer columns map positionally). Suites at close: pytest
538/3, vitest 777/1, check 0/0, Playwright 87/9 + BRIDGE_E2E 96/96 (full
pyodide run vs real mock server; wheel re-vendored — same 2.0.0 name),
mkdocs --strict green. **Hardware-verified live on the Scarlett 2i2
digital loopback** (`dev/bla_soundcard_check.py`, 8/8: 2×2 identity to
1e-17 with both outputs driving — the orthogonal solve works through
the physical path). Docs: `docs/web-logger/nonlin.md`. TODO.md gained
an 11-item BLA follow-ups section (PC/NI verification queued for a
Windows session; use_output_as_ch0 webui exposure; calc_tf_averaged
latent JsProxy indexing; worker-offload for low-Δf generation).

Earlier (2026-08-03): two Dependabot security bumps merged (PRs #9, #10 —
both lockfile-only, `webui/package-lock.json`): dompurify 3.4.11→3.4.12
(transitive via jspdf; GHSA-c2j3-45gr-mqc4) and postcss 8.5.16→8.5.25
+ nanoid 3.3.15→3.3.16 (dev, transitive via vite; GHSA-r28c-9q8g-f849,
high — source-map path traversal). `npm audit` now 0 vulnerabilities.
Verified before merge: registry integrity hashes checked independently,
check 0/0 + vitest 681/1, and the built CSS is BYTE-IDENTICAL across the
postcss bump; dompurify is bundled but unreachable (nothing calls
jspdf's `doc.html()` — figure.ts uses jsPDF + svg2pdf.js only). NB
there is no `.github/dependabot.yml`, and that is DELIBERATE: repo
setting `dependabot_security_updates` is enabled, which scans the whole
dependency graph (npm AND pip/pyproject) and raises a PR only for a
real advisory. A dependabot.yml would additionally opt into ROUTINE
version-bump PRs — unwanted churn during lab testing. 0 open alerts as
of 2026-08-03.

As of 2026-07-11 (freq-navigator arc — PUSHED; deployed at HEAD):
**The frequency navigator shipped end-to-end** (design
`dev/plans/2026-07-11-freq-navigator-design.md`, plan
`…-plan.md`; Tore's ask: kill the zoom-fit-home-zoom loop in modal
fitting). NyquistBrush is GENERALISED into `FreqNavigator` on all
freq-x views (frequency + every tf type incl. Bode; toolbar toggle,
auto-open in the Fit stage + on Nyquist, per-view `navigator`
override): a **progressive scope ribbon** (⤢ scopes the strip to the
window; the thin full-extent ribbon appears only when scoped; scope =
`viewState.freqScope`, NAVIGATIONAL only — never feeds calcs, not in
undo history, and NOT persisted: `viewState.serialize()/restore()`
turn out to have no app callers, now a TODO.md item), **client-side
peak-step ‹ ›** (`lib/plot/peaks.ts` — prominence-gated max-envelope
detection + keep-width targeting, span/10 first step from wide-open,
log = ratio semantics) and **fitted-mode ticks** (strip = mode map;
fit → › → fit). Pure webui — no engine/wheel rebuild. Suites: check
0/0, vitest 681/1, Playwright 85/7 (fit @engine incl. tick asserts),
pytest 347/3, mkdocs --strict green.

Earlier (2026-07-10 evening, round 10 — PUSHED):
**Jim Woodhouse's first hands-on feedback**
(`dev/2026-07-10-round10-jw-feedback.md`; his test archives in
`dev/example_data/`, deliberately untracked). Three fixes: **Load Data
now APPENDS** when data is already loaded (`loadDataset(ds,
{append:true})` — merges into the existing dataset doc, keeps the live
modal fit, ignores an appended file's ModalData; the old logger's
"Add on load"); **JW time-file .mat import fixed** — V2.9a TIME
captures save `indata/buflen/freq/dt2/tsmax` with NO `npts`, the
importer's time branch KeyError'd on `npts` (guitar_string4_5mar_1.mat
now imports 200000×1 @ 40 kHz; axis from indata's own length; tsmax is
a scale marker, data already physical — no rescale); **error toasts
pin open** until × (JW couldn't copy one before it vanished; explicit
timeout still overrides). Suites: pytest 347/3, check 0/0, vitest
660/1, Playwright 81/7, mkdocs --strict green; wheel rebuilt. Round 10
is PUSHED + DEPLOYED; **round-10b addendum** (also pushed):
`selection.shiftLines` is FAMILY-aware — data sets and fit pseudo-sets
shift independently, a whole-set solo advances to its family's next
set (lockstep when both families solo) — fixing "‹ › drop the fit line
when a soloed/1-channel data set is selected" (the old clean-solo
exception judged via trayFocus, which filters fit sets; the Tray
exception is deleted, shiftMode = any line subset).

Earlier that day (round 9 **hardware-verified on the PC**): bridge_hw_check 44/44 incl. new check E on all three devices;
the multiplexed `max_input_fs` division confirmed live (6003 2ch
captures at exactly 100k/2 = 50 kHz — DAQmx accepts running AT the
aggregate limit; 6212 400k/2; DSA 9234 keeps 51.2k per-channel) and
regression-guarded (`test_lpf_log_respects_per_channel_max_rate` +
a 6212 anti-alias proof: an unfiltered 2 kHz log folds a 1300 Hz tone
in-band at ~0.5 V, lpf_on crushes it >40 dB). The day's testing found
and FIXED four real bugs: (1) **AO shared-clock mis-rating** — the
6212 routed the AI sample clock as AO source even when output_fs ≠
the AI stream rate, so lpf_on + stimulus played the drive 100x fast
(now rate-gated; hardware-verified); (2) **resample_to_fs missed
exact ratios for coerced capture rates** — the 6003's 80 MHz timebase
coerces 48 kHz→48019.2077 Hz, whose 833/5000 back-ratio is past
limit_denominator(1024), landing "8 kHz" lpf logs at 8003.2 Hz (now a
Stern–Brocot simplest-in-tolerance fallback with a 2^19-tap FIR cap;
also un-no-ops resample-to-match between near-identical rates);
(3) **webui bridge output defaults** — an enabled-but-untouched
output group sent amp 0 / f1 0 / f2 0 (a windowed DC pulse) while the
chip claimed "sweep 0.3V 10-500Hz" (bridge.ts now uses the card
defaults); (4) **soundcard stream leak** — start_stream overwrote
REC_SC without closing the old InputStream (fatal on single-handle
MME under RDP, where it blocked every bridge log after configure;
plus the documented lpf unfiltered fallback now also covers an
oversampled OPEN being refused — PortAudio check_input_settings
approves rates InputStream then rejects). Windows-PC infra unlocked:
Playwright ran here for the FIRST time — 86/86 incl. all 7 bridge
e2e (needed `npx playwright install`, hand-started webServers — the
config commands are POSIX-only — and the new PYDVMA_PYTHON override
in bridge.spec.ts; bare `python3` is the MS-Store stub on Windows);
webui/public/pyodide vendored (never fetched here — engine boot
failed from the served dist until `bash scripts/fetch-pyodide.sh`).
Soundcard under RDP: paths work but capture is digital silence, only
44.1k opens, no default input — see the rdp-audio-quirks memory.
Suites at close: pytest 407/19 (hardware live), vitest 653/1, check
0/0, Playwright 86/86, mkdocs --strict green. Engine wheel + dist
rebuilt at HEAD.

Earlier that day (round 9 as landed on the Mac): third feedback batch
(`dev/2026-07-10-round9-feedback.md`): **CWT wavelet Q is a slider**
(4–64 + exact box to 128, nFFT feel) with **voices/octave AUTO by
default** (`autoVoicesForW0` = ladder ≥ max(16, 0.6·w0) — Morlet tiling
bound, default CWT unchanged; explicit pick pins it, legacy files with
hand-picked voices load pinned); **logging digital low-pass toggle**
(Setup full, off by default): fs keeps its meaning, `lpf_on` makes the
capture oversample at the device max (`streams.max_input_fs` — NB
multiplexed NI devices: ai_max_rate is AGGREGATE, divided by channels)
and resample down behind `analysis.resample_to_fs` (rational polyphase
Kaiser FIR, 96 dB stopband, zero-phase; DSA-coercion-safe; clip check
on the RAW peak; `lpf_capture_fs` recorded; web-audio path records at
native rate + engine-resamples); and a **Time-view Resample tool**
(match-a-set dropdown with fs values + custom fs; down = anti-alias
decimation, up = band-limited interp — NOT linear, which images; toast
Undo one level; derived results recompute). NI hardware verification
was pending — now DONE, see above. Engine wheel rebuilt (same 2.0.0
name). Suites at the Mac close: pytest 340/3, check 0/0, vitest
652/1, Playwright 79/7, mkdocs --strict green.

Earlier (2026-07-09, round 8):
Tore's second feedback batch landed
(`dev/2026-07-09-round8-feedback.md`): the **fit summary chip is
draggable + minimisable** (module-scope UI state survives re-mounts;
re-clamps on expand so an edge-parked chip never clips its buttons;
z-index above the legend so it can't park ungrabbably under it);
**‹ › shift a selected line subset** as a group
(`selection.shiftLines` — per-SET circular rotation so a ch+fit pair
cycles together and a one-line fit set stays put; all-on and
clean-set-solo keep the old stepping); a **header computing chip**
(`BusyChip` — actions.busy OR damping.busy OR engine 'loading' →
"starting engine…"; 300 ms delay-in so fast calcs never flash it;
indeterminate by design, the worker has no progress frames); and a
**docs audit** (stale "Nyquist brush in flight" fixed; all-hidden Fit
refusal, Best-match-ignores-visibility, multi-set compose rule, and
the round-8 features documented; mkdocs --strict green). Suites:
check 0/0, vitest 648/1, Playwright 78/7.

Earlier that day: **rounds 7 through 7h — the whole first
lab-testing feedback day — are fully landed, PUSHED, and DEPLOYED (CI
green; the live app carries 4c92545).** The 7d–7h additions on top of
what's described below: legends + coherence now EXPORT with figures per
their toggles (SVG legend overlay follows the restyle contract;
e2e pixel-diff round-trip); the **JW-logger .mat import** was fixed
twice over — coherence columns attach as `tf_coherence` instead of
poisoning fits as fake TF channels (guitar file: fit railed at the
window edge before, fn=182.13 ζ=0.0085 after), then the layout was
matched to Tore's RECOVERED original MATLAB source (V2.9a: `freq`=fs,
`dt2`=[n_time, n_spec_cols, n_son], yspec interleaves [H,coh] pairs) —
survey of that source produced the "Old-logger feature review list" in
TODO.md; **fit self-awareness**: per-mode phase-significance ⚠ (>30°
from 0/180° → check TF type) + Refine divergence warning (>10% fn move
→ toast with Undo); **the modal fit got a structural upgrade** —
`estimate_global_constants` (linear re-solve of complex constants +
per-channel global RH/RL·ω⁻² residues at fixed poles) now powers the
global reconstruction, and `modal_refine` is VARIABLE PROJECTION
(poles-only nonlinear; rescued a railed seed to a physical 234 Hz mode
on the real guitar file); and **fits follow visible lines** — the
legend/tray tri-state selects exactly which line(s) are fitted (solo =
fit one), with the Fit card showing "N of M lines". Suites at close:
pytest 328/3, vitest 642/1, `npm run check` 0/0, Playwright 77/7.
Gotchas that bit: griffe-strict docstrings fail the docs CI (one param
per Args line, returns in prose; gate with `python -m mkdocs build
--strict`); Playwright ONLY from webui/.

Earlier that day — round 7b:
Clean Impulse is an on/off TOGGLE (raw stashed + cleaned cached, never
re-cleans its own output; save writes the applied copy); legend
defaults SE. Round 7c: CWT ladders widened (w0 + voices/octave to 64);
the damping panel sits in a RIGHT-hand column on wide screens (charts
stacked, click-to-expand fills the plot region and pops back; narrow
keeps the below-dock); every damping chart saves as its own PNG via the
Save Figure delivery + restyle contract (charts follow the
self-contained-SVG rules: xmlns + data-role + CHROME hexes) and the
band table saves CSV; the export audit's one correctness gap — Bode
exporting ONLY its magnitude pane — is fixed (getSvg composites both
panes, flattened; e2e-guarded). CI gotcha learned: gate on `npm run
check` (app tsconfig, ~172 files), NOT bare svelte-check (~104) — the
bare form missed a real rune-shadowing error that failed CI.

All nine round-7 items are done (dispositions:
`dev/2026-07-09-round7-feedback.md`): sono axis controls actually work
now (the toolbar was fed [0,1] extents and setRange('sono') was never
read — e2e-guarded end-to-end since); the zoom toolbar docks in a
`.plot-nav` strip above the plot instead of floating over the data;
**the interactive damping panel** replaces the inline fn/Qn box
(peaks mode: the restored Qt decay-fit plot + draggable threshold line
+ draggable start-time line over the sonogram, `peak_threshold`
promoted to a real analysis parameter; bands mode: NEW
`calculate_damping_by_band` — Butterworth ladder ('all'/oct/1-3rd/
1-10th-dec) + Schroeder EDC → EDT/T20/T30/T60/band-Qn); CWT wavelet-Q
(`w0`) exposed in the Sono card; Clean Impulse now auto-recomputes
existing derived results; modal fit lines got a local|global toggle
(all sets/chans, first-class pseudo-sets, pink overlay retired);
legend wraps to columns >10 entries + compact dot-grid mode. Engine
wheel rebuilt (same 2.0.0 filename). Latent bug fixed on the way:
damping as a session's FIRST compute parked forever (no engine.boot()
kick — see the calcDamping comment). Suites on this Mac: pytest 319/3
skipped, vitest 623/1, svelte-check 0, Playwright 72/8 (hardware +
capability tests only run on the Windows PC).

Round-1..6 context (2026-07-05..08): six feedback/build rounds
delivered the whole `dev/plans/2026-07-07-full-gui-replacement-plan.md`
roadmap; live at torebutlin.github.io/pydvma/app/ (+ /lite/, + docs
with a full Web Logger section).

**What ships:** the three modes (Pages analysis + Web Audio soundcard,
no install; `pip install pydvma[serve]` -> `pydvma-serve` local bridge
with mock/soundcard/nidaq drivers + wheel-embedded UI + `--settings`
-> /config Setup prefill; JupyterLite). Acquisition: Setup basic/full
(processing-off defaults, NI group: IEPE/terminal/fs ladders/voltage
rails capability-clamped), pretrigger (armed, editable samples,
status events; browser AND bridge; hardware-verified sample-exact on
NI), output stimulus (signal_generator parity, browser + bridge),
persistent mini-oscilloscope + Live scope (FFT/Welch-PSD, narrow-rail
strip). Analysis: FFT/PSD/CSD-pair (E[X*Y]) /TF+coherence/Clean
Impulse, sonogram STFT|**CWT** (dependency-free Morlet) + damping
fits (both methods), unit-aware axes, Δf-intent resolution, live
recompute. Modal fit: Fit 1/2/3, **multi-set shared poles**
(TfDataList joint fit), Reject, **Refine** (auto-revert), per-mode
mute/delete/undo, fit-as-tray-card (dashed recon lines, normal line
controls), ModalData persists in .dvma (Python-readable). Scaling:
**Best Match** (via calibration factors) + **x(iω)^p display
transform** (non-destructive by design — divergence from Qt
documented). Calibration dialog (sensitivity+units). Export: .dvma /
MATLAB / CSV (file.py parity), PNG/PDF figures (theme-invariant).
Axis-nav: hover-expand toolbar, curl undo/redo (snapshot history),
Nyquist real/imag + draggable freq brush (live, 1 undo/gesture),
Bode per-pane y, coherence axis. Dark theme (no-flash, toggle).
Legacy files load forever (2019 pre-list pickles normalised; derived
kinds seed views; orphan TF convention chIn=null).

**Engineering notes that keep biting:** 32-bit WASM rejects big
NOMINAL strided views ('array is too big') — fixed via direct
as_strided in calculate_cross_spectrum_matrix AND the sonogram
(_spectrogram_complex_lowmem, byte-identical, scipy-pinned); CWT was
memory-bounded by design. Nested FFI payloads are JsProxy/JsNull —
glue uses .get/getattr/`not x`, JS omits null keys. The deployed
subpath (/pydvma/app/) is e2e-guarded (engine base-URL bug class).
SVG: scoped CSS BEATS inline presentation attributes — an opaque
.plot-bg { fill: var(--surface) } silently covered the sono heat
canvas for weeks while fill="transparent" sat ignored; canvas-pixel
and attribute assertions stayed green throughout. Rendering claims
must be verified on SCREENSHOTS of visible composited pixels (the
sono e2e now does; keep that standard for any layered-canvas work).
The engine wheel (public/pypi, gitignored) rebuilds via
webui/scripts/build-wheels.sh — keep ENGINE_WHEELS
(webui/src/lib/stores/engine.ts) in sync on version bumps: the
hard-coded `pydvma-<version>-py3-none-any.whl` filename must match the
rebuilt engine wheel or the app breaks at boot (as of v2.0.0). As of the
native-engine work (2026-08-17), this same wheel also carries the
compute-ops module `pydvma/engine.py` — so an engine-op edit is invisible
to the browser (vite no longer bundles it) until `npm run vendor:wheels`
rebuilds the wheel.

**Suites at close:** pytest 352 / 15 capability-skipped (Windows PC,
all NI hardware live); vitest 592; svelte-check 0/0; Playwright 69 +
bridge e2e 7/7 (BRIDGE_E2E=1 vs a real spawned server).

**The Windows NI recheck is DONE** (2026-07-08, this PC — full
write-up in `dev/2026-07-08-windows-ni-recheck.md`): full pytest
green with hardware live; the standing multi-channel gap is closed
(real 4-ch bridge capture on the 9234 + 4-ch live scope and Log in
the built UI); pretrigger + output sweep verified through the bridge
on all three devices (`dev/bridge_hw_check.py`, 38/38 — a reusable
headless harness, run it against `pydvma-serve --driver nidaq` after
any acquisition-path change); both round-D notes eyeballed in the
real UI with real caps ("output clamped to device rail ±4.24 V";
"device runs at 8533.3 Hz (requested 8000)"). The recheck's NEW
finding is FIXED (task_01e8edaf): the webui acquire store's
`reclampOutputFs` now stages `output_fs` from the effective output
device's `device_caps.ao_max_rate` whenever the input fs exceeds it
(MySettings otherwise defaults output_fs = fs and the 6003 rejects
the log), and Setup shows "output runs at 5000 Hz (device AO
limit)" — verified end-to-end on the real Dev3 (bridge-payload
check + a real UI log through vite + `pydvma-serve --driver
nidaq`).  The NEWER finding from that verification is ALSO FIXED
(its spawned session, merged same day): an unset NI/mock
`output_device_index` now follows the resolved input device when
the output driver matches the input driver (options.py), instead of
silently defaulting to device 0 — previously a Dev3 input drove AO
on the cDAQ (mis-routed stimulus / rail errors on multi-NI
benches). Hardware-verified: Dev2-input + unset output routes the
sweep out of Dev2's own AO.

**v2.0.0 IS RELEASED** (2026-07-08 evening): PyPI carries the fat
wheel + sdist (`pip install "pydvma[serve]"` works cold), the
`v2.0.0` tag is pushed, and the GitHub release (CHANGELOG body +
artifacts) is published. The sustainability surface is live
(CITATION.cff with Tore's ORCID, docs/about/support.md, FUNDING.yml
Sponsor-button link — NO payment routes by design until the Cambridge
Enterprise conversation). The JOSS paper draft moved OUT of the repo
to Tore's OneDrive (Work Research/Projects/2026_pydvma_paper/paper) —
he authors it personally. **The Qt GUI was REMOVED** (Tore's final
confirmation after the round-6 parity audit): `dvma.Logger` /
`dvma.Oscilloscope` raise actionable tombstones (`_REMOVED_NAMES` in
`pydvma/__init__.py`); the last Qt version is the **`qt-final`** git
tag.

**NEXT SESSIONS: Tore is lab-testing solo over days/weeks — expect
FEEDBACK-driven work, not feature waves. `TODO.md` is the single
canonical pickup list** (web-logger follow-ups, hardware ideas,
housekeeping, deferred items, and Tore's release/sustainability admin
threads — Zenodo DOI, CE, JOSS). Feedback trail:
dev/2026-07-08-round6-feedback.md and earlier; full history in git.
IEPE with a live accelerometer is verified (accel on cDAQ1Mod1/ai1;
`dev/iepe_accel_check.py`); `dev/bridge_hw_check.py` is the reusable
headless NI harness for after any acquisition-path change.


Auto-loaded by Claude Code at the start of every session. Contributors
and collaborators: the concrete filesystem paths below are for the
**maintainer's Windows development machine** (``C:\Users\tb267\...``)
and don't apply on Mac/Linux — translate them to your own paths or
put personal overrides in ``CLAUDE.local.md`` (which stays
gitignored). The rules themselves (edit master directly, verify
hardware-touching code before handing back, docstring discipline,
etc.) are repo-wide conventions worth following regardless of OS.

## Workflow (solo developer)

- **Edit directly on `master`** in the main repo folder
  (`C:\Users\tb267\Documents\GitHub\pydvma`). Don't create feature
  branches for isolation — the sole developer uses `git revert` or
  `git reset` as the undo button.
- Exception: genuinely risky or multi-file refactors can still use a
  branch; ask before creating one.
- Commit small, coherent changes to `master` as you go. Don't batch a
  session's worth of edits into one commit. Push only when the user
  explicitly asks.
- Worktrees under `.claude/worktrees/` are for Claude's isolated
  exploration only; prefer not to use them for iterative development
  against real hardware.

## Iteration mechanics

- The main repo is installed editably (`pip install -e .`), so saved
  file changes are immediately live in the notebook kernel.
- Recommend `%load_ext autoreload` + `%autoreload 2` in the first
  notebook cell so no kernel restart is needed.

## Environment

- Windows 11, Python via `C:\Users\tb267\anaconda3\python.exe` (base
  conda env). No per-project env.
- `pytest` available from base; tests live in `tests/`.

## Hardware (for NI acquisition work)

Three NI devices are connected on this Windows machine:

- **USB-6003** — low-cost; AO is software-timed (no hardware AI/AO
  sync possible). **Multiplexed AI**: single ADC scanning the
  channel list, so samples across channels are skewed by the inter-
  channel convert time, not simultaneous.
- **USB-6212** — M-series; hardware-timed AO, supports shared-clock
  AI/AO sync. **Multiplexed AI**: single ADC scanning the channel
  list (same sample skew caveat as the 6003).
- **cDAQ-9174 chassis** with module `cDAQ1Mod1` = NI 9234 (4-ch AI)
  and `cDAQ1Mod2` = NI 9260 BNC (2-ch AO). Shared-clock sync via
  chassis timebase. **Simultaneous sampling**: both modules are DSA
  (delta-sigma) with per-channel ADCs/DACs, so all channels are
  sampled (and output) at the same instant — no inter-channel skew.
  **IEPE/ICP excitation** is supported on the 9234 (not the 6003 or
  6212); discrete legal currents are `0.0` or `0.002` A. Anti-alias
  LPF is automatic and locked to the sample rate (delta-sigma
  inherent — not user-configurable).

**BNC loopback is wired ao0 → ai0 on each device** — that's the
standard test stimulus. Self-contained: the user does not need to be
physically present to tap a hammer or similar. **An IEPE
accelerometer (~100 mV/g class) is plugged into cDAQ1Mod1/ai1** (as
of 2026-07-08) — it sits motionless on the bench, so expect only a
noise floor (~30 µV rms) plus the cold-start bias transient, but it
lets IEPE excitation be exercised against a real sensor chain
headlessly (`dev/iepe_accel_check.py`). Stimulus-dependent
tests (e.g. `test_pretrigger_with_stimulus`) run an AC-stimulus
preflight (`_has_ao_to_ai_loopback` in
`tests/test_acquisition_hardware.py`) and auto-skip on any device
whose loopback isn't producing signal, so adding or removing cables
just changes which tests run — nothing breaks CI.

- **Caveat (this specific USB-6003 only):** the loopback sits on a
  breakout box and there is some evidence the `ao0` / `ao1` screw-
  terminal labels on this unit may not match the silicon channels
  reported to nidaqmx (i.e. the label says `ao0` but it might be
  wired to `ao1`, or vice versa). If AO→AI tests on Dev3 start
  failing after a re-wire, physically swap the wire between the two
  AO terminals as a first sanity check before suspecting a hardware
  fault. Not believed to affect other 6003 units — just this one.
  The wire is currently left in place so tests stay runnable.

## Verify, don't assume

Before writing code against an external library (esp. `nidaqmx`,
`sounddevice`), verify the real API up front:

- `python -c "import nidaqmx.constants as c; print([x.name for x in c.ProductCategory])"`
- Inspect `dir(obj)` on a live object, or check the upstream source.

A unit test with a fake object only proves the code matches the fake —
it does not prove the fake matches reality. The 2025 `C_DAQ_CHASSIS`
vs `COMPACT_DAQ_CHASSIS` bug came from exactly this gap.

## Tests — build them as you go

Every behaviour-changing edit should either have a test (new or
updated) or a reason not to. Split by where they can run:

- **Mac-runnable (no hardware):** pure-Python logic — `_ni_backend`
  enumeration + channel-string construction, signal generation, FFT /
  TF maths, datastructure round-trips. Use mocks for nidaqmx.
- **PC-only (NI hardware plugged in):** live acquisition, pretrigger
  timing, AO loopback, clock routing. These live in
  `tests/test_acquisition_hardware.py` and auto-skip on Mac via a
  module-level `nidaqmx` detection check.
- **Parametrize over whatever is plugged in.** Don't hard-code
  `device_index=0` in tests — discover devices at collection time and
  iterate. Hardware varies (USB-6003, USB-6212, cDAQ chassis with
  different modules) and tests should keep working as devices are
  swapped in and out.
- **Cover with AND without pretrigger.** Pretrigger changes the call
  path significantly (buffer re-init, callback interaction, timeout
  fallback). Both must be exercised. The "with" variant should drive
  the AO → BNC loopback to produce a real trigger event.

## Run hardware checks yourself before handing code back

Since this Windows machine has all three NI devices connected and
Python + nidaqmx work from the shell, verify NI-touching code by
running it headlessly from the terminal (`python -c` or a small
inline script) before asking the user to try it in the notebook.
GUI is not required for driver / callback / trigger logic. Catch
hardware-surfaced bugs at write time, not at notebook time.

## Docstrings

- Write a docstring for every new public function, method, or class.
- When reading or editing an existing function, check its docstring
  against current behaviour and update any inaccuracy you notice —
  even if the edit itself was unrelated. The published MkDocs site
  (`docs/`) is generated from these, so drift becomes user-visible.
- Include hardware constraints and conventions you discover
  (voltage ranges, terminal-config requirements, clock routing
  limits, sample-rate ladders on DSA modules) in the docstring of
  the function that enforces or depends on them. Don't bury them in
  `# comments` — the rendered docs won't pick those up.

## Releasing — the three silent traps

Each of these produces a *working* artifact that is quietly wrong, so
none of them shows up as an error. Check them explicitly.

**1. Stage the UI before building the wheel.** `pydvma/_webui` is a
gitignored staged copy that the build backend simply zips — it does
**not** read `webui/dist`. Skip the staging step and the fat wheel
ships whatever UI was staged last time, *together with its matching
engine wheel*, so it is internally consistent and boots happily while
serving a months-old app. Order:

```bash
(cd webui && npm run vendor:wheels)    # rebuild the ENGINE wheel for THIS version (gitignored!)
python scripts/stage_webui.py          # runs npm run build, mirrors dist -> pydvma/_webui
python -m build --sdist --wheel        # both flags: the bare form yields a LEAN wheel
```

Verify by listing the wheel: `pydvma/_webui/pypi/` must contain the
engine wheel for *this* version, and the embedded `assets/index-*.js`
must reference that same filename.

The engine wheel has the same trap one level down: `webui/public/pypi`
is gitignored too, so on any machine other than the one that last
built it, `vite build` copies a STALE engine wheel into `dist` while
`ENGINE_WHEELS` already names the new one — the served app then fails
at boot. Run `vendor:wheels` first, every time, on the machine that
builds the artifacts (2.4.2 nearly shipped this way from the Mac).

**2. Version bump touches five places, not one.** `pyproject.toml`,
`pydvma/datastructure.py`, `CITATION.cff`, `CHANGELOG.md`, and
`ENGINE_WHEELS` in `webui/src/lib/stores/engine.ts`. Only the first two
are test-enforced. A stale `ENGINE_WHEELS` does **not** 404 under vite —
the SPA fallback hands micropip `index.html` and it fails deep in the
install. Prove it by booting the app, not by checking a status code.

**3. After the upload, re-check the traps on the artifact PyPI actually
serves.** A `dist/` proof on the build machine proves nothing when the
upload comes from a different machine (2.4.1: built on the PC, uploaded
from the Mac). Download the published wheel and re-run both checks —
`zipfile` for `pydvma/_webui/pypi/pydvma-<version>-*.whl`, grep the
bundled `assets/index-*.js` for that same filename, and hash every
`pydvma/*.py` against `git show v<tag>:<path>`.

Extras are separable: `[serve]` is the bridge alone (`websockets`), and
an absent acquisition backend is skipped **silently** — no error, the
driver's whole section just vanishes from `--list-devices`. Test a
release by installing the built wheel into a clean venv, never from the
editable checkout, which already has the backends present.

## Scope discipline

See `TODO.md` for the roadmap; it's organised by phase. Don't
freelance Phase D items when doing Phase A work.
