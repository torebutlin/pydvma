# pydvma — TODO / Backlog

The big pre-web-UI backlog is **done**. Across 2026-06 → 2026-07 the
package gained a real test suite, a vectorised analysis core, the
`nidaqmx` NI migration (USB-6003 / USB-6212 / cDAQ-9174, hardware-
verified), and — the headline — a complete **browser web logger**
(`webui/` + `pydvma-serve`) that reached full parity with the old Qt
GUI, which has now been **removed** (last Qt version: the `qt-final`
git tag). 2026-08 added Scarlett/soundcard capture-rate correctness and
the Schoukens BLA **Nonlin** stage. The decision trail and per-round
detail live in `dev/` and the git history; this file tracks only what
is still open, as one consolidated list.

## Backlog — web logger & analysis

### iD44 and acoustics follow-ups (2026-11-09)

Design: `dev/plans/2026-11-06-id44-acoustics-design.md`; bench notes
`dev/2026-11-06-id44-bench.md`; docs `docs/web-logger/acoustics.md`.

- **Noise statistics** (Leq, L10/L50/L90, histograms, stationarity) over a
  long recording. Tore post-processes for now; design wanted before any build.
- **Mic frequency-response correction** from a calibration chart: normalise
  the chart to 0 dB at the calibrator frequency, apply as a display
  transform like the weighting. The M23 is flat to ±0.3 dB to 790 Hz and
  about +1 dB at 10–15 kHz, so this matters only for the top octaves.
- **dB SPL on the live scope**, and fast/slow time-weighted SPL.
- **Band-level table export** (CSV of the octave/third-octave band levels the
  frequency view draws).
- **Per-unit measured gains.** pydvma stores profiles per MODEL; a unit's
  measured stops (an iD44's differ by up to 0.8 dB per channel) live in the
  user's launch code, and Setup forgets typed gains on reload. Options: a
  small per-unit file keyed by device name, or persist Setup's gains per
  device in the browser like the carried calibration. Tore's call.
- **Choosing a device by name probes every other device** (found
  2026-11-09, pre-existing since v2.3.0): `MySettings(device=<name>)` ->
  `devices.resolve` -> `inventory` runs `entry_usable_rates` for each
  device, and PortAudio on macOS implements `check_input_settings` by
  OPENING a stream, so it touched a Scarlett 2i2 that another program was
  using (logged `-9986` at 192 kHz). On the 2i2 a second stream stops the
  first. Probe only the devices whose name matches, or use the CoreAudio
  ladder (no stream) wherever `_coreaudio.native_rates` answers.
- **`/engine` takes 4 GiB frames from any Origin** (final review, Minor 8).
  `/ws` and `/engine` accepting any Origin is pre-existing (the `?enginehost=`
  flow relies on it), but the long-recording cap raised the blast radius: a
  hostile page visited while serving can make the server allocate up to 4 GB.
  Gate `journal_set` and frames over 256 MiB on `is_local_app_request` (the
  file ops already are) — a design call, since it refuses a cross-origin
  `?enginehost=` client a long recording.
- **The journal rewrites the whole session file on every autosave** (final
  review, Important 2). After a long recording each ui change (hide a line,
  rename) ships and spills ~600 MB (4 GB at 20 channels × 9 min). Time is fine
  (0.5–0.7 s, off the event loop); disk is the cost, and `spill_failures` is
  counted but never shown. Post/spill ui-only changes less often than data
  changes, or skip the spill above a size with a WARNING; surface spill
  failures. Docs now state the file's size.
- **Python never writes `channel_calibration`** (provenance): a `log_data`
  with `channel_sensitivities` saves Pa with no record of how. Stamp a
  `'sensitivity'` entry from `channel_sensitivities`, or add
  `TimeData.set_channel_calibration`.
- **Carried calibration is keyed by device NAME**: two iD44s on one Mac share
  it. Append the CoreAudio UID when two devices share a name.
- **A served Setup per-channel-rows e2e** (a stub `device_caps` fixture): the
  Default-row gap was found live, which an e2e would have caught.
- **iD44 on Windows**: device names, WDM-KS/WASAPI behaviour, rate
  switching; not yet tried.
- **The mic path is assumed to be the line path + 10 dB.** Measured on the
  line path only (2026-11-09); a TRS-to-XLR cable from line out 3 (phantom
  OFF, tones at -80 dBFS and below) would measure the mic stops directly.
- **96 kHz**: how many optical inputs CoreAudio reports (the manual says 8
  via SMUX); not checked, to avoid switching the rate on the bench.
- **The `no_signal` input-health threshold** wants a check with phantom off
  and a mic unplugged on a real channel.
- **The Yeti** (USB mic) is a separate clock: fine for spectra, never for
  TFs against the iD44. Documented only if someone asks.

### Long-recording follow-ups (2026-11-06, iD44 Task 11)

Measured with `dev/long_capture_check.py`; numbers in
`dev/2026-11-06-id44-bench.md` ("Long recordings"). The fixes landed for
the wire caps, the journal, the restore choice, websocket compression,
stored `.dvma` members and idle buffers; these were measured or traced and
left, as each is a redesign rather than a fix:

- **The browser holds everything as float64, in several copies.** A
  bridged capture lands as one Float64Array (now parsed once, no extra
  copy), but `recordingToItem` copies the time axis, every calc op's
  `timePayload` copies axis + data (`Float64Array.from`) and `encodeFrame`
  copies them again, and the time view's `column()` (plot/model.ts)
  allocates a fresh per-channel copy on every model rebuild. For 4 ch x
  5 min that is ~0.6 GB per copy. Not measured in a real browser (the
  harness is headless); a run of the served app at that size is the next
  check. Options: share the store's arrays on the socket path (the copy
  exists for the pyodide worker's transfer), memoise `column()`, store
  float32 (a format change).
- **The default PSD on a long record returns an Nc x Nc x Nf coherence
  matrix.** 10 half-overlapped frames over 150 s are 27 s long (Δf
  0.037 Hz, 654 546 bins): 382 MB back for 8 ch, worker peak 5.1 GB. Cxy
  grows as Nc² x duration, so 20 ch x 5 min would return ~4.2 GB of it
  alone. A long record wants a Δf-intent default (seconds per frame) or
  Cxy on demand (the CSD pair only).
- **`.dvma` stores the time axis as a full float64 array** (115 MB per
  5 min at 48 kHz, whatever the channel count). `(t0, fs)` would do, but
  it is a format change.
- **Stored members trade size for speed.** Members over 16 MiB are no
  longer deflated: a 5 min, 4 ch save is 576 MB where deflate gave 282 MB
  for soundcard-like noise (float32 samples widened to float64 deflate to
  ~50 %), but deflate took 27-29 s in Python and 14.5 s on the browser's
  main thread per autosave. If file size matters, deflate level 1 in a
  worker, or float32 storage, would get most of it back.
- **websockets keeps the last inbound frame of a connection** until the
  next one parses (its parser's local): up to one capture-sized buffer per
  idle `/engine` connection, released by the next ping/pong (20 s).
- **On macOS an idle serve still shows GBs after a long recording**
  (footprint 1.1 -> 3.5 GB over the 8 ch x 150 s harness run). That is
  libmalloc keeping freed large blocks for reuse, which footprint counts:
  tracemalloc in the serve process shows no growth across repeated
  calc/journal/file ops (live: the journal's document, the recorder's
  buffers and websockets' last frame). Windows and glibc hand large blocks
  back on free. Only worth acting on if a Mac lab session runs short of
  memory (`malloc_zone_pressure_relief` after a large op).
- **`container._read_array` reads a member whole, then `np.load` copies
  it** (2x transient on load); `zf.open` streaming would halve it.

### Working folder / fit-line follow-ups (2026-10-22)

- **`/ws` and `/engine` accept any Origin.** The working-folder file ops
  are gated per connection by `savefolder.is_local_app_request` (Origin
  netloc == Host, loopback host), but the sockets themselves are not, so
  any page open in the same browser can drive acquisition or compute on
  a running `pydvma-serve`. Pre-existing. Suggested rule: refuse the
  upgrade (403 in `process_request`) unless Origin is absent (Python
  clients) or a loopback origin on any port, which keeps `?enginehost=`
  from a local vite server working (`engine-native.spec.ts`).
- **Refine still falls back to the WHOLE axis on a sparse band**
  (`modal_refine`, fewer than `max(4, 2·n_modes + 2)` points), the
  fallback the global reconstruction dropped in favour of the nearest
  points. On a coarse averaged TF its poles and constants are then set by
  noise far from the modes. Same fix (`_nearest_rows`) likely applies.
- **The fade made a wrong TF type visible.** With the residues no longer
  extrapolated, a fit made as Acceleration on a mobility shows its true
  (wrong) shape away from the peak, and the ⚠ phase warning does not
  always fire (5.7° on the webui fixture). Consider suggesting the TF
  type whose fit leaves the smallest residual, or warning when the
  modes-only line disagrees with the data just outside the band.

### Tray-delete follow-ups (2026-10-22)

The tray × now removes a set from the document (`actions.removeSet`),
not just the card, so a later Save no longer writes deleted sets (the
3C6 lab's accumulating files). Two edges remain:

- **A capture deleted within the 2 s autosave debounce returns in the
  session.** The serve journal registers each capture at birth as
  pending and clears it only when a posted document provably contains
  it. Delete the capture before the first post that would have held it,
  and no post ever does, so it stays pending: `session.data` and a
  Restore bring it back. Rare in practice (it needs a delete within 2 s
  of the capture landing). A fix: the app tells the journal which ids
  it dropped, or the posted document lists them.
- **Deleting a fitted set keeps its Modal fit card.** As before the fix,
  the fit is its own card, cleared by its own ×. Its `ModalData` then
  links to a set the document no longer holds, and Refine on that fit is
  a silent no-op (its spec lookup finds no set). Decide whether a set's
  × should clear a fit that spans it, with the fit's Undo.

### `dvma.launch` / `Session.apply_settings` follow-ups (2026-10-16)

The untouched-`pretrig_threshold` item is DONE (`MySettings` defaults to
`None` = 5 % of full scale, `options.pretrig_level`, in 2.7.0), and so
is the second-launch handshake traceback. Still open:

- **The served-settings mapping skips several Setup fields.**
  `serveConfig.mapServeConfig` (shared by the boot prefill and
  `apply_settings`) ignores `VmaxSC`, `input_gain_db`, `input_mode`,
  `oversample`, `capture_fs`, `lpf_on` and `channel_sensitivities`, all
  of which Setup can hold, so a soundcard lab cannot set its full scale
  or gain from the notebook. Mapping them is mechanical, but each needs
  the same present-null-clears rule and a vitest, and `VmaxSC` /
  `input_gain_db` must not be sent together (Setup's own rule).
- **A killed serve leaves its `/engine` workers running.** After a day
  of e2e runs on the Mac (2026-10-22) there were 114 orphaned
  `multiprocessing` processes (parent launchd, cwd the repo, numpy
  loaded): the per-connection engine workers and their resource trackers
  of `pydvma-serve` processes the specs' teardown had killed. Idle, but
  each holds memory. Check what a lab kernel restart or a closed
  notebook does to `dvma.launch`'s workers: memory pressure on the lab
  PCs is what corrupted the 2i2 captures (hardware-lessons-learnt §5).
  Workers could watch their parent (exit when the pipe closes or the
  parent pid changes), and the e2e teardown could kill the process group.
- **A running live monitor keeps its stream after a settings change.**
  Same as a Setup edit by hand: a new rate or channel count reaches the
  hardware at the next capture or monitor start, so the mini monitor
  shows the old geometry until restarted. Restarting it automatically
  when a stream-affecting field changes would suit both paths.

### Vibration Apps CSV import follow-ups (2026-10-06)

`import_from_vibration_apps_csv` (the 3C6 Transfer function app's CSV,
format `vibration-apps-tf-csv 1`; note in
`dev/2026-10-06-vibration-apps-csv-import.md`) landed with H1 only, by
Tore's choice. Open:

- **H2 handling in pydvma** (not now, Tore 2026-10-06). `TfData` has no
  field for an H2 estimate, and nothing in pydvma computes one. Options:
  a field beside `tf_data` (container + webui codec + plots), or a second
  `TfData` per measurement flagged as H2. **This import is affected when
  it lands**: `file._vibration_apps_dataset` reads only `H1_re`/`H1_im`
  and ignores the file's `H2_re`/`H2_im`, so it should start reading them
  into whatever H2 becomes, with a test on the example fixture.
- **`H_power` from the app** (decision for Tore). A newer column in the
  same format: |H| from powers alone, sqrt((Syy - Snn)/Sxx) with the
  room's noise taken off, no phase, empty for a stepped sine. The app's
  answer where a wandering loop delay (Bluetooth, AirPlay) spoils H1.
  Ignored by the import today. If wanted: a magnitude-only `TfData`
  flagged so phase plots and modal fits leave it alone, or a field. Same
  shape of decision as H2, so decide them together.
- ~~**Python joint modal fit silently mis-indexes sets on different
  frequency axes**~~ — FIXED 2026-10-06: every set is fitted on its own
  points (poles shared, columns weighted equally), and the app no longer
  interpolates onto the first set's axis (`_align_fit_list` deleted).
  Tests in `tests/test_modal_mixed_axes.py`.
- ~~**`export_to_csv` problems**~~ — DONE 2026-10-06 (lossless-export
  round, `dev/plans/2026-10-06-lossless-export-design.md`): CSV and MATLAB
  exports carry the `.dvma` manifest and every array, and `load_data` /
  Load Data read them back exactly. Follow-up worth having: a `.mat`
  renamed without its extension is not recognised (MATLAB v5 files start
  with a `MATLAB 5.0 MAT-file` text header that `sniffFormat` and
  `load_data` could check, as they check the zip magic for `.dvma`).
- **TF card shows meaningless estimator fields for sets with no time
  data** (cosmetic, pre-existing). An imported TF (Vibration Apps CSV,
  JW .mat, any orphan TF) shows "frame 0.00 s, nFFT 2, Δf = fs/2" in the
  TF stage card. Grey out or hide the estimator group when the selected
  set has no time series.

### Found by the docs review (2026-09-29)

Running every documented example turned up code issues. The docs now
describe today's behaviour and show only calls that work. Three
self-contained fixes were offered as separate tasks: the file functions
(positional `filename`, a clear no-Qt error, JW import with no filename
or on a pydvma `.mat`, `DataSet.save_data` overwrite, `best_match` with
`freq_range=None`), `modal_fit_single_channel` always raising plus the
NaN DC bin from `multiply_by_power_of_iw` at power ≤ −2, and the app's
**Export Matlab** writing no `*_cal_factors`/`*_units` (Python's does;
the 2.5.0 CHANGELOG claims both). **All three LANDED 2026-09-29** and
their docs workarounds are lifted (the Export Matlab follow-up is W4).
Still open beyond those:

- **Decisions for Tore:**
  - ~~`signal_generator` silently rescales to the output rail~~ —
    DECIDED 2026-09-29: warn. Landed: `OutputRescaledWarning`, relayed
    to the app as a pinned toast (bridge `warning` frame; the Web Audio
    generator reports its own scale-down).
  - ~~Window defaults differ by entry point~~ — DECIDED 2026-09-29:
    `window=None` everywhere in Python. Landed.
  - ~~The Qt no-filename dialog~~ — DECIDED 2026-09-29: removed; a
    missing filename is a TypeError, `parent` stays as a deprecated
    no-op until 3.0. Landed. **3.0: drop `parent` from the file
    functions' signatures.**
  - The app's IEPE switch is all-channel (a list in `--settings` is cut
    to its first entry), so mixed IEPE / non-IEPE recording has to go
    through Python. Per-channel IEPE in Setup?
- **Smaller bugs** (all reproducible from the docstrings now written):
  - A `PlotData` passed as `time_range=` to `calculate_tf` (and the
    averaged TF/CSD) is stored in `settings.time_range`, so
    `save_data` then fails with "not JSON serializable".
  - Plotting mutates data: `plot_tf_data` writes 1 over NaN coherence,
    `plot_sono_data` writes 1e-16 over zeros in `sono_data`.
  - `export_to_matlab` / `export_to_csv` check for an existing file
    before adding the extension, so `filename='data'` silently
    overwrites `data.mat` / `data.csv`.
  - `calculate_cross_spectra_averaged` has no ensemble compatibility
    check (unlike `calculate_tf_averaged`).
  - `DataSet.clean_impulse` leaves stale derived lists in the copy;
    `update_dataset` attaches `modal_data_list` to the old dataset;
    `remove_data_item_by_index` sorts the caller's list in place and
    fails on a numpy int; `add_modal_reconstruction('replace')`
    overwrites the last item whatever it is; `PlotData(...)` ignores
    its three arguments; `clean_impulse` adds `impulse_cleaned` to its
    input.
- **Docs leftovers:** Sphinx roles remain in the non-rendered docstrings
  of `serve.py`, `container.py`, `engine_host.py`, `_coreaudio.py`,
  `_win_audio.py`, `_soundcard_specs.py` and private `streams.py`
  helpers. The JupyterLite notebook (`lite/content/pydvma_analysis.ipynb`)
  still installs `seaborn`, which pydvma no longer needs. The Qt-era
  root notebooks are under Housekeeping.

### Transfer-function calibration follow-ups (2026-10-14)

The Calibrate dialog's **Transfer function** section landed (a factor on
the TF ratio itself, for 3C6's free-mass calibration; Best Match now
writes it instead of the channel factors). Found on the way, left open:

- **An adopted (from disk) `FreqData` keeps its stored
  `channel_cal_factors` when the app's channel calibration changes.**
  `syncStoredTfCal` keeps a stored TfData in step on every
  serialization, because the loader trusts it; a stored FreqData is not
  synced, so a notebook reading `freq_data_list` after an in-app
  recalibration of a loaded file sees the old factors until the FFT is
  recomputed and re-saved. Same fix shape, but it would overwrite a
  FreqData factor someone set deliberately in python (which the app does
  not honour today either) — decide whether the app should honour a
  python-set FreqData factor the way it now honours a TfData one.
- **An "across sets" TF's calibration is not saved for python** — it
  rides the owning set's ui state only, because the ensemble TF itself is
  not materialised (see "Ensemble TF materialisation" below). For 3C6
  this matters only if a calibrated averaged TF is wanted in a notebook.
- **A loaded linked TfData is always drawn with `chIn = 0`** (pre-existing
  `sliceForLoadedItem` convention), whatever its `settings.ch_in`. A TF
  calibration read from such a file is keyed to that same `chIn`, so it
  is consistent, but a python TF computed with `ch_in=1` displays wrong
  regardless.

### Calibration round follow-ups (2026-09-18)

The calibration assessment of 2026-09-18 landed nine fixes (CSD
calibration, the power-spectrum relabel, the Best Match prompt + Undo,
the calibrated modal fit, the NI range read-back, the two stale
channel-count bugs, `CrossSpecData`'s cal default, and calibration
metadata in the CSV/Matlab exports). It then left five QUERIES for Tore
and three pieces of scoped WORK. **The queries are answered and built**
(2026-09-18, second session) — kept below as the record of what was
decided and why, since each records a design rule worth not
re-litigating. W1 landed with Q1; W2 and W3 remain open, and W4
was added 2026-09-29.

#### Queries — ANSWERED and DONE

- ~~**Q1. Rename the `psd` mode?**~~ **DONE — option (c) plus W1, both
  at once.** Tore's call was "do PSD properly": the frequency stage now
  offers **FFT / Power / PSD / CSD**, where *Power* is the old quantity
  under its right name (`unit²`) and *PSD* is a genuine density
  (`unit²/Hz`). One `calc_psd` fills both, via the new
  `CrossSpecData.enbw_hz`. The internal mode id moved too (`'psd'` →
  `'power'`, `'density'` added) with `migrateFreqMode` handling saved
  view state; the density deliberately did NOT inherit the `'psd'` id,
  which would have silently changed what an existing file shows. Note
  the rename and the new quantity shipped together here, having been
  scoped apart in Q1/W1 — the reason for keeping them apart was that
  conflating them is how the original mislabel happened, and that risk
  is answered by the two modes being separately named and separately
  tested, not by shipping them in separate releases.
- ~~**Q2. Should a genuine volts capture label its axis `(V)`?**~~
  **DONE — yes.** `calibration.capturedInVolts` judges it from the
  STORED capture settings (`device_driver == 'nidaq'`, or a `VmaxSC`
  moved off 1.0) rather than from live acquisition state, which is the
  one change from the query's sketch: it means a reopened file and a
  python-written one answer identically, with nothing extra persisted.
  `SetArrays.unitsAreVolts` lets `'V'` count as a real unit for that set
  alone. NB a consequence worth knowing: an uncalibrated NI TF axis now
  reads `|H| (V/V)` where it used to read `|H|`.
- ~~**Q3. Where should an uncalibrated soundcard's `VmaxSC` be
  entered?**~~ **DONE — (c), both.** Setup → full → levels gains a
  **full scale (for calibrated volts)** field, shown exactly when
  `devices.calibration_status` says `uncalibrated`, wired to
  `MySettings.VmaxSC`; and the Calibrate dialog's sensitivity label now
  reads `FS / (unit)` with an explanatory note when the samples are not
  volts. A stated `input_gain_db` still wins — the two are never sent
  together, since the server derives `VmaxSC` from the gain and would
  override an explicit one.
- ~~**Q4. Re-calibrating after a modal fit: warn, auto-refit, or
  ignore?**~~ **DONE — warn.** `setCalFactors` raises a toast naming the
  set when a fit exists for it, saying the mode constants are in the
  previous units and that fn / ζ / Q are unaffected. Best Match passes
  `warnFit: false` per set and raises ONE warning for the whole run; its
  Undo raises none, since restoring the old factors puts the fit back in
  the units it was made in. A no-op re-apply of identical factors is
  silent.
- ~~**Q5. Parenthesise stored TF unit strings?**~~ **DONE for new
  writes; old files deliberately left alone.** `analysis.wrap_unit` (+
  the JS twin in `lib/model/calibration.ts`, pinned by the shared
  `UNIT_WRAP_VECTORS`) wraps a compound unit before composing, so a TF
  stores `(m/s2)/N`. The query's "needs a read-side normalisation too"
  turned out to be unbuildable and unnecessary: `'m/s2/N'` cannot be
  split back into numerator and denominator without guessing, and no
  display path reads a stored TF unit string anyway — the webui builds
  the ratio from the source channels' units, and an orphan TF shows no
  ratio unit at all. So old files keep their strings and nothing
  misreads them.

#### Work (scoped, no decision needed)

- ~~**W1. A genuine density view.**~~ **DONE**, with Q1 above.
- **W2. An ensemble ('across') TF displays with the OWNER set's cal
  factors** even though it averages several sets. Correct when the
  members share a calibration, misleading when they do not. Tied to the
  already-deferred ensemble-TF materialisation (the derived-data item
  below), so best done with it.
- ~~**W3. No e2e coverage for the Best Match prompt.**~~ **DONE**
  2026-11-13: `e2e/best-match.spec.ts` (@engine) drives the "ref TF"
  picker and the real prompt, from Tore's report that the prompt said the
  reference's own factor would be replaced.
- **W4. App and Python resolve a TF's export calibration from different
  places** (found 2026-09-29, closing the app's missing `.mat` keys).
  Both data exports (CSV header, `.mat` `tf_cal_factors` / `tf_units`)
  are identical on the same data. On a TF loaded from a file, though,
  the app builds the factor and unit from the SOURCE channels, while
  Python's `file._column_calibration` reads the values STORED on the
  TfData. Seen on the webui's own `impulse.dvma`, which predates
  `wrap_unit`: the app writes `(m/s)/N`, Python the stored `m/s/N`.
  Aligning that one string gives byte-identical `.mat` files after the
  header timestamp. So Q5's "no display path reads a stored TF unit
  string" holds for display but not for Python's exports. The same
  split would show in the factor if a TF's stored ratio ever disagreed
  with its source channels. Options: accept and document it; or have
  Python's exporters derive the ratio from the `id_link`ed TimeData when
  it is present, falling back to the stored values. Low stakes: the
  numbers agree and only the old unit string's wrapping differs.

- ~~**Native engine, stages 3–4**~~ — **DONE** 2026-08-18/19
  (`dev/2026-08-18-session-journal-round.md`; plan
  `dev/plans/2026-08-18-session-journal-launch-plan.md`). The session
  journal (`pydvma/journal.py`, serve ownership with captures
  registered at birth, crash-recovery adoption, `/engine` journal ops)
  and `dvma.launch` / `Session` (`pydvma/session.py`) both landed with
  full suites green. Committed locally, **not pushed**, and **not yet
  live-verified** — the round doc's next-lab-visit checklist is
  unticked. NB one deliberate asymmetry recorded there: the app's
  autosave `journal_set` is **not** generation-checked (the app owns
  the whole document, so it has no partial-write race to lose); only
  `Session.push`, a partial writer merging into what it read, carries
  the check, and a notebook push racing an autosave serialises through
  push's bounded retry loop. NB the journal has a **frame ceiling**:
  each autosave posts the WHOLE document in one `/engine` frame, so the
  sink is guarded at 192 MiB against serve's 256 MiB `max_size` — a
  session past that keeps its browser-local autosave and drops only the
  server copy (an unguarded over-cap frame closed the socket with 1009
  and re-killed the engine on every autosave). The refusal is no longer
  silent: `setJournalOverflowNotice` raises a ONE-SHOT toast saying the
  server-side copy is stale from here while the local autosave is still
  current — landed in the derived-data round, once including a sonogram
  on Save made the limit reachable in ordinary use (one all-channel
  sonogram of the 30 s × 51.2 kHz × 4 ch bench case is ~139 MB, so two
  measurements cross it). If real sessions routinely approach it, the
  fix is chunked or delta posts, not a bigger number.
- ~~**Real-app-over-socket e2e coverage gap**~~ — **CLOSED** by
  `webui/e2e/session-journal.spec.ts` test 1, which drives the REAL
  app against a spawned `pydvma-serve`: Log Data (mock driver) → Calc
  FFT → plot lines, all through the native `/engine` socket, before it
  goes on to test the restore. (`engine-native.spec.ts` still uses the
  `?engine=1` probe page for its own low-level checks; that is now
  supplementary rather than the only socket coverage.)
- ~~**Derived analysis views are not part of the session document**~~ —
  **DONE (2026-08-19), not yet live-verified.** Round doc:
  `dev/2026-08-19-derived-data-save-round.md`; plan:
  `dev/plans/2026-08-19-derived-data-save-plan.md`. Save now
  materialises the computed FFT and TF into the document as real
  `FreqData`/`TfData` items, each stamped with `source_signature` (an
  FNV-1a-64 hash of the SOURCE samples + rate, computed identically in
  `pydvma/_signature.py` and `webui/src/lib/codec/signature.ts`) and
  `source_settings`; a broken chain is flagged **⚠ source changed** on
  the tray card with click-to-rederive, never silently trusted or
  silently recomputed. Re-saves replace by lineage. Once materialised
  the items are ordinary document items, so they ride the autosave, the
  journal and `Session.data` — which is what closes the
  restore-brings-back-data-only gap this item was raised for.
  Sonograms are stored behind an explicit save-time prompt (Tore's
  design: only when computed, This channel / All channels / Don't
  include). Subset save/export landed as the "Choose sets…"
  split-button, with `DataSet.subset` / `save_data(sets=…)` for parity.
  **Deferred remainder, still live:**
  - **Ensemble ("across sets") TF materialisation.**
    `calc_tf_averaged` derives one curve from every working set but
    hangs it on the first, so a single-source stamp would name one
    member's `id_link` and hash one member's samples — an edit to any
    other member would read as an intact chain, exactly the failure the
    signature exists to catch. Needs the JS multi-source signature
    (python's `source_signature` already accepts a list) AND
    list-valued-`id_link` load seeding, since a list link reloads as an
    orphan set today and the flag could not attach to it.
  - **CSD / PSD (`CrossSpecData`) materialisation** — deferred whole
    this round; the slices live outside the freq/tf shapes the
    materialiser handles.
  - **Provenance-dialect normalisation** — app-written
    `source_settings` use the webui's camelCase knob names, python's own
    stamps use snake_case. Both agree on `calc` (and `method` for
    sonograms), and a reader keys off those; documented in
    `docs/web-logger/dvma-format.md`. Worth unifying if anything ever
    needs to read the settings generically.
  - ~~**Sink-overflow toast**~~ — **DONE** in the same round's final
    review (see the journal item above); the 192 MiB guard now tells the
    user once instead of only the console.
  - **Pre-round files still duplicate derived items on a repeated
    notebook push.** Every derived item minted from now on carries a
    `unique_id`, but one loaded from an older file has none and so has
    no identity to merge on. A composite-key fallback (kind + `id_link`
    + settings) was deliberately NOT built — recomputing or re-Saving in
    the app gives the item an id, which is the honest repair.
- **`dvma.attach(url)` — session API against an externally started
  serve** — `launch()` owns the server it returns a handle to, so a
  notebook cannot currently get `session.data` / `session.push` against
  a `pydvma-serve` someone started from a terminal (or a second kernel
  wanting to read a colleague's running session). The design doc names
  this as the natural follow-on; it needs the journal ops driven as a
  *client* over `/engine` rather than reached in-process, so `Session`
  would grow a second backing implementation. Deliberately out of
  scope for the stages 3–4 arc.
- **Calc completion parks in a hidden page (rAF)** — with the page
  `document.hidden` (background tab, or an embedded/hidden webview)
  a calc's engine round-trip completes — request sent, reply decoded,
  the socket client's pending entry resolved (verified to that depth,
  2026-08-18) — but the action then parks awaiting an animation frame:
  "computing…" forever, no lines, no error, until the page is visible
  again. Applies to mock and nidaq alike; a visible or Playwright
  browser completes instantly. Real-user impact is only "finishes when
  you return to the tab", but it blocks hidden-webview automation and
  the exact await-rAF site is still unlocated — worth finding and
  making visibility-independent.
- **Serve HTTP HEAD requests log noisy websockets tracebacks** — an
  external health probe (or a browser's favicon/preflight-style
  request) sending `HEAD` instead of `GET` produces an "unsupported
  HTTP method; expected GET; got HEAD" traceback on stderr for every
  hit. Consider answering `HEAD` explicitly in
  `BridgeServer._process_request` instead of letting it fall through to
  the websocket handshake rejection.
- **DampingPanel doesn't format NaN consistently** (pre-existing on
  pyodide; now equally reachable through the native engine) — the
  per-mode chip's `Qn={f.Qn.toFixed(0)}` renders the literal text "NaN"
  when a fit produces one (`webui/src/components/DampingPanel.svelte`
  ~429), and the start-time/threshold inputs render `NaN` as their
  value text too (`String(dmp.startTime)` etc, ~306–313) — both should
  get the same `fmt1`-style em-dash treatment the metrics table already
  uses.
- **`pydvma/engine.py` MemoryError remedy messages are stale** — the
  PSD/STFT sizing-error text ("too large an internal buffer for the
  browser engine…", ~205 and ~295) predates the native engine and is
  now wrong when a native-hosted calc hits its own (much higher) 8 GiB
  ceiling. Reword to be host-aware, or drop the "browser engine" phrase
  and just name the ceiling that was actually hit.
- **Vestigial `_accepts_kw` old-wheel probes in `pydvma/engine.py`**
  (~74–97) — these existed to guard against the browser running a
  cached engine wheel older than the glue calling it. Now that glue
  ships *inside* the wheel it rides in (Task 1 of the native-engine
  arc), glue can no longer be newer than its own wheel, so the probe is
  dead weight. Safe to simplify once confirmed there's no equivalent
  skew risk on the native path (a stale installed `pydvma` vs. a newer
  one only in `webui`'s vendored copy) — check before deleting.
- **Round-11 deferred (2026-08-12,
  `dev/2026-08-12-round11-3c6-lab-feedback.md`):**
  - Live incoming time-domain preview during a log — the monitor
    stream already flows during a capture on both paths, so the data
    exists; round 11 shipped the determinate progress bar + waiting
    banner instead. Revisit if Tore still wants to *see* the signal
    mid-log.
  - σ_NL/σ_n overlay entries in the REAL plot legend (round 11 added
    an in-card key beside the σ toggle; the legend model builds from
    viewEntries only, `plot/model.ts` ~794).
  - Web Audio pretrigger THRESHOLD control — the bridge path got the
    unit-aware field; the browser path keeps its 0.05 FS default
    (`provider.ts` documented follow-up).
  - Manual axis-limits popover commits BOTH axes on a single field
    edit — typing an x limit pins y at the shown extent (same family
    as the round-11 sticky-auto fixes; `ZoomToolbar.svelte` fields).
  - CWT damping over a NARROW band (< ~1.5 octaves): the historic
    auto peak threshold (`10·median/max`) picks nothing — a user who
    narrows hard must also drop the threshold slider. Changing the
    auto rule would move existing numbers; decide deliberately.

- **Webui exposure of `use_output_as_ch0`** — verified working and
  multi-channel-correct (prepends ALL commanded AO columns, cal factor
  1.0; `pydvma/acquisition.py` ~423). **Round-11 investigation found a
  REAL rate bug on this path**: on an lpf (decimating) log the output
  is resampled UP to the capture rate (`acquisition.py` ~236-248) but
  prepended to data already decimated to the target with no matching
  down-resample (~423-438) — the prepended column is wrong by exactly
  capture/target. Python-API-only (unreachable from the webui). Fix
  before any UI exposure. Alignment is assumed-not-measured
  — and NB the 2026-08-11 commanded-x measurement (the "NI commanded-x
  start-sync gap" tracker below) showed the AO-vs-capture offset is
  RANDOM per capture even on a routed-clock 6212, so the prepended
  column's time alignment is decorative on every current path; any UI
  exposure should say so. No UI control for it since the Qt removal.
- **Setup controls for the new capture settings** — `capture_fs`,
  `oversample`, `input_gain_db` and `input_mode` are all accepted over
  the bridge wire (the `configure` whitelist is derived from the
  `MySettings` signature) but Setup exposes none of them. The Setup
  "full" panel is where they belong, next to the NI voltage rails.
- **`calc_tf_averaged` indexes nested payloads directly**
  (`pydvma/engine.py` ~301-319, `s['time_axis']` etc.) — by
  the module's own JsProxy convention (documented in `calc_bla`'s own
  docstring) this is a latent bug on the real browser path. Verify the
  'across' ensemble TF path from a real browser session and switch it
  to `_get()`.
- **Multisine generation runs on the main thread** — an `O(N · lines)`
  cosine sum per capture (the preflight peak guard and each real
  capture in `webui/src/lib/stores/bla.ts` `start()`); at a fine Δf
  (large N) this freezes the UI for seconds per capture. Consider
  worker offload, or reusing the preflight-generated buffers instead of
  regenerating them.
- **Automated amplitude-level sweeps (BLA)** — V1 is manual re-runs at
  each level; the overlay (separate sets in the TF view) already works.
- **Odd multisines / detection lines** for even-vs-odd nonlinearity
  discrimination — out of scope for BLA V1 (design doc, "Out of
  scope").
- **Coherence overlay ignores line fade state.** The σ_NL/σ_n overlay
  applies `OPACITY[v.state]` (`webui/src/lib/plot/model.ts` ~830), but
  the coherence line a little above it (~765) still hardcodes
  `opacity: 0.7` regardless of the line's tri-state fade. Apply the
  same multiplier there.
- **Nonlin card's first impression on a 1-channel setup** blocks with
  "no response channels" as soon as an excitation is enabled (its one
  captured channel becomes the measured drive, leaving none for a
  response). Consider nudging the channel count up automatically on
  entering the stage.
- **DSA first-run coercion (BLA)** — the coerced sample rate is only
  known after a configure round-trip, so the first BLA run on a
  coercing device (e.g. the 9234) can abort mid-design with "start the
  run again" (`webui/src/lib/stores/bla.ts` `start()`). Consider
  forcing an automatic configure round-trip in preflight so the first
  run already knows the true rate.
- **Outputs table caps at `MAX_OUTPUT_ROWS = 8`**
  (`webui/src/components/cards/BlaCard.svelte` ~96) — fine for the
  hardware in the lab today; revisit for a larger AO device.
- **CSD phase** — the glue must return the complex `Pxy` so the CSD
  pair view can show phase (currently magnitude only).
- **Browser pretrigger threshold control** — expose the trigger
  threshold in the browser Acquire UI (the bridge already has it;
  browser uses a fixed 0.05).
- **CSD pair auto-enable on a hidden channel** — selecting a CSD pair
  should re-enable a channel that is currently hidden.
- **Orphan-fit browser e2e** — Playwright cover for the round-6
  orphan-TF fit crash (task_c158292c; was running in its own session
  in the `claude/determined-haslett-6448df` worktree — check whether
  it finished and merge or redo).
- **PWA manifest** — installability (manifest first; offline caching
  later, and only wired to deploy hashes — a stale service worker
  serving an old build is the failure mode to design against).
- **Narrow-band CWT damping memory optimisation** — a prototype was
  reverted because the `10·median/max` peak-detection heuristic
  misbehaves on narrow bands. Round-7 made the threshold a real
  user-controllable parameter (interactive panel), which removes the
  heuristic-dependence blocker — revisit on its own now.
- **Dark-mode contrast verdicts (Tore)** — deliberately shipped as-is
  and awaiting his call: the green Save Dataset button is white-on-
  green ≈2.7:1 and solid-indigo buttons ≈3.6:1 in dark. Bump if they
  bother him in use.
- **View-state persistence** — `viewState.serialize()/restore()` exist
  (round-trip ranges, legend, navigator scope — vitest-covered) but
  nothing calls them in the app; wire into autosave/restore so axis
  ranges, legend placement and the navigator scope survive a reload.
- **Round-7 leftovers (small):** sono `y lin|log` + `colour dB|lin`
  toggles stayed in the toolbar for one-click access — fold into the
  popover if Tore still finds the bar busy. LOCAL fit lines only exist
  right after a full Fit (the engine returns empty local slices on
  recon/refine/mute recomputes); return local slices from those ops if
  the toggle should survive a mute.

### Publication figure follow-ups (2026-11-24)

- Firefox: the PNG's embedded-font draw is unverified (Firefox is not installed on the Mac); Chromium and Safari 27.2 are verified.
- ~~x tick numbers collide below ~60 mm~~ Fixed by the axis-ticks round: print lays its ticks out at its own width.
- A large legend below the axes grows the figure a lot at narrow widths (30 rows at 90 mm is about 255 x 484 pt): columns fit the frame width, per the design.
- Dense time-data PNGs are about 1 MB (transparent 1.13 MB) at 600 dpi.
- Characters the font lacks are measured at 0.5 em, so CJK set names can overrun the card or canvas in the PNG.
- No canvas-size guard: a 300 mm Nyquist is 7087 x 7087 px (iPad Safari's ~16.7 Mpx limit would give "toBlob returned null").
- Vestigial inline CHROME hexes in PlotSurface/DampingPanel and their DARK_MAP entries are no longer used by any figure: remove them or keep them deliberately.
- Renderer hardening: `printFigureSvg` does not validate `widthMm` (callers clamp); a non-finite legend fraction writes NaN (fall back to SE); the grow rule compares against the slot for square panes; the bottom margin counts the hidden Bode top-pane x label; Bode panes' edge y ticks can touch in the 9 pt gap; 'best' counts vertices, not segments; points are collected for every pane though only pane 0 is used.
- Test gaps: marker cx/cy vs path vertices; x-label clamp and end-tick rule; R9 below-legend numbers; columns-keep-a-card; faded label inside its group; figureBytes dispatch; viewFigure all-off legend and sono-without-image; width blur-clamp/preset UI; legend e2e beyond a left-margin drag and Time-view presets; min-width overflow path.
- Small cleanups: OFL.txt header and the subset script name a macOS system path; design.md's "~150 per inch" should read 288; the printFigureSvg docstring repeats PRINT_CHROME hexes; withEmbeddedFont silently no-ops without a root; img.decode() rejection message; clampFigureWidth maps +-Infinity to 160; the width note/preset buttons lack aria wiring; escAttr per legend row.

### Line colour and thickness follow-ups (2026-11-27)

- The ⋯ pop-up sits outside the narrow drawer's focus trap and has none of its own: Tab from its last button leaves it.
- It closes on a press outside through a bubbling `window` pointerdown; a handler that stops pointerdown would leave it open (listen in capture).
- `selection.setLineColor` accepts any string; only the load path checks `#rrggbb`. Guard the store too.
- `tests/plot/legendGrid.test.ts` builds `LegendEntry` without `weight` (tests sit outside `npm run check`; runtime covers it with `?? 'normal'`).
- With ⋯ always shown, a hovered card's name has about 25 px less room (cal and × appear beside it).
- Automatic colours are still handed out afresh on a reload, so after deletes the unpicked lines can come back in other colours than they were saved in (never clashing with a pick); saving every line's colour would pin them, at the cost of `ui` keys on every item.
- The compact dot-grid legend does not show a line's weight.

### Axis tick follow-ups (2026-11-30)

- "−" can equal auto on very short axes: the linear fallback (no step fits) ignores the level's spacing.
- "+" adds no minor lines once the fallback has thinned the labels (a Nyquist axis, ticked at a shared step, keeps them).
- The exponent form (`2.0e-7`) applies to frequency below 10 kHz and to phase axes when the span is under 1e-6, not only to plain axes.
- A degenerate domain (lo = hi) labels its one tick with 0 decimals.
- Offset tiny spans can print identical exponent labels (the old `fmtTick` rule, kept).
- Tick values are merged at 12 significant figures, so a span below ~1e-11 of its offset loses ticks.
- The property tests do not check minor spacing or the unit back-conversion (kHz/ms values to Hz/s).
- The fit-distance formula is duplicated in `chooseLinear` and `chooseLog`.
- Print settle loop: the fallback branch is not pinned by a test, its docstring omits the no-fitting-pass case, and nothing checks directly that the drawn ticks are the ones rebuilt at the final frame.
- The grid level word's accessible name is just "auto"/"fine": give it an `aria-label` and the buttons `aria-pressed`.
- The level word hides by viewport (≤ 480 px), not by the toolbar strip's width.
- On a phone the grid group widens the toolbar, which sets the plot column's width (the page already overflowed at 375 px).
- The coherence axis at finest with an auto range like [0.95, 1] can touch the y2 label.
- `DampingPanel` rebuilds `monoMeasure(10.5)` on every render.
- Nyquist at ≤ 90 px with micro-unit labels can still end with one number on an axis (the finer-step fallback does not check it keeps two; a 1e-6 step would).
- On the finer shared Nyquist step, greedy thinning can space one axis's labels unevenly (`0, 20, 60`); keeping every k-th multiple would be regular (0.4 % of prints, mostly 70–80 mm).
- Docstrings: `axisTicks` still says linear axes have minor lines only at levels 1 and 2 (a forced step keeps thinned ticks as lines at −1/0 too); `AxisSpec.step` and `chooseLinear` omit the 0.4 em floor on those lines.
- The finest level can draw fewer grid lines than finer on some plain axes (pre-existing).

### Overlap calibration tables: refining them with more compute (2026-12-04)

The overlap tool reads m and the damping correction off Monte-Carlo tables
(`pydvma/_overlap_tables.py`, built by `dev/overlap/make_tables.py`). The
shipped tables are a budget compromise. Their noise is judged against each
cell's own 16–84 % spread (about 190 trials per half-run, 380 shipped), not
pinned to 5 % of the median. A machine with a CUDA GPU (e.g. an RTX 3090)
could do much better.

- **Where the time goes.** Measured on the Mac, one trial at m = 3,
  R = 1000 (third-octave) takes 4.65 s to synthesise and 5 ms to compute the
  statistics. That trial sums 17,570 modes over 21,651 bins. So the modal sum
  in `_overlap_sim.synthetic_frf` is about all of the cost at large R. In the
  small cells the cost is mostly the GOE eigenvalues: a whole
  `_GOE_BLOCK = 2000` tridiagonal solve is done even when only ~60 modes are
  needed, so size the blocks to the need.
- **GPU route, keeping the tables honest:**
  - Run only the modal sum on the GPU, with CuPy (`cupy-cuda12x`) and an
    `xp` array module in `synthetic_frf`. Batch several trials per call.
  - Use float64. The 3090's FP64 rate is 1/64 of its FP32 rate, but even so
    it is about 100× a CPU core for this sum, and float64 avoids any worry
    about resolving ωₖ² − ω² at η ~ 1e-4.
  - Keep the random draws (natural frequencies, modal constants) in numpy on
    the CPU, so a seed gives the same structures.
  - Keep `band_statistics` on the CPU, so the tables still come from the
    exact estimator code the tool runs.
  - Check a sample of cells against the CPU path before trusting it.
- **What more compute buys, most useful first:**
  1. Trials enough to pin every median to 5 %, the original criterion. The
     Task 5 pilot put that at 10–53 h of shipped run on 8 Mac workers; the
     R = 1000 column alone needs ~2 h. The hard cells are low m (0.1–0.15),
     small R, and the transfer tables. Per-(m, R) trial counts would spend
     the trials there.
  2. Simulate the filled cells. Cells with m·R > `N_MAX_MODES` = 3000 are
     copied from the largest simulated R for that m. m = 30 at R = 1000 is
     30,000 modes.
  3. Extend R to 2000 (the design's range; shipped is 5–1000) and densify
     the 15 × 9 (m, R) grid to cut interpolation error. The R = 1000 edge
     bites now: at m = 1, R = 1000 about half the seeds read past the
     tables and fall back to 'separate' (14/30 in the acceptance run).
  4. A resolution axis (3–6 bins per half-power width). The tables assume
     the ≥ 3-bin readings match the 6-bin generation. At small R the raw
     width under-reads (~0.35 of true at R ≈ 10), so the gate, which judges
     the raw width, needs ~9+ bins per width before a heavily damped band
     counts as resolved. A resolution axis would let it judge the true
     width.
  5. A mode-shape axis (e.g. sin·sin, α = 9/4). Needed, not conditional:
     with sin·sin shapes (α = 2.25) read as Gaussian, m reads high at
     m = 10: 15 % over 30 seeds, 23 % over 200 seeds.
  6. Keep the raw per-trial statistics as well as the three quantiles, so
     the tables can later be re-derived, smoothed in m or bootstrapped
     without rerunning.
- **Rebuilding.** `python dev/overlap/make_tables.py --full --workers N
  --seed 0` (`--full` defaults to the shipped 380 trials; `--trials T`
  overrides). Check two independent half-runs (`--seed 1`, `--seed 2`)
  agree before shipping. Any change to the preprocessing or the
  statistics bumps `ESTIMATOR_VERSION` and regenerates every table.
  `tests/test_overlap_calib.py` regenerates one shipped cell (100 trials,
  about 3 s) and checks it against the shipped medians.

### Overlap core follow-ups (final review, 2026-12-05)

Deferred by the final review of the overlap core (they change estimates
and need their own validation, or are housekeeping). The lab-data report
is `dev/2026-12-05-overlap-validation.md`.

- **Peaks are found on a padded range**, which the final review flagged
  for modes at the band edges. Probably part of the n low bias (median
  n/n_true 0.80 on synthetic data, Task 7). Check how a mode at or just
  past a band edge is counted, and in which band.
- **Transfer-table α scaling is approximate.** `alpha_scale` rescales
  the transfer tables by (α−1)/2 as it does the point tables, but the
  transfer product u·v of two independent shapes has kurtosis α², so
  that factor is only approximate there; check it against simulation.
- **Octave bands near f_max.** `sliding_hann_mean` truncates its window
  at the end of the axis, so for an octave band near f_max the top rows'
  window (up to f·√2) is one-sided and their sliding means D and P are
  biased. Decide whether to correct those rows or leave them out.
- **One `curves_at(R)` in `_overlap_calib`** for `invert_m`,
  `_median_read` and `evidence`, which each interpolate the tables in R
  their own way (review item M9.4).
- **NaN η_lo/η_hi leave n_lo/n_hi NaN** beside a finite m interval; the
  n interval should come from what is finite, or say why it is missing.
- **The near-limit caution misses a seed whose raw width over-reads.** At
  m = 3, R = 30, 6 bins per width, 13 of 14 seeds with a variance m
  ('statistical' or 'undecided') carry it;
  seed 5 reads a raw half-width of 6.11 bins with η 3.06× the truth and
  has none (non-strict xfail in `tests/test_overlap_acceptance.py`). A
  raw-width threshold high enough to catch it would also flag most
  well-resolved bands (at 12 bins per width the raw half-widths span
  4.3–12.2); the resolution axis (tables item 4 above) is the fix.
- **The default top (0.45·fs) reaches past an instrument FRF's reliable
  range.** With the default `f_range`, four instrument lines that are
  point by name (both cellos, the unnamed admittance, one keyboard line)
  read 'transfer': above ~5–10 kHz Re H changes sign, so 'auto' suggests
  no type and falls back to 'acc' (fraction 0.18–0.31); with
  `fallback_type='vel'` they still read 0.70–0.90. Over the report's
  analysis range they read point (fraction 1.00). Pass `f_range`, or find a
  trusted top from the data.
- **Run the zero-margin acceptance cases once on Windows or another
  BLAS** (rows 6 and 13 of the report's synthetic table pass with no
  margin; a seed could flip. Rows 16 and 19 were zero-margin before
  round 2: 16's η is now a non-strict xfail, 19 now has 2 'statistical'
  seeds against fewer than 15).
- **`tests/test_overlap_acceptance.py` adds about 65 s** to every pytest
  run; mark it slow or cache its runs.
- **Split `pydvma/overlap.py`** when plan 2 touches it: pooling and
  `evidence` are clean seams.
- **The mass interval understates its error at low mode count.**
  `M_lo`/`M_hi` carry the density's interval only, not the scatter of
  `Re<Y>` when a band holds a few modes. See the Findings section of
  `dev/2026-12-06-overlap-app-round.md`; the fix is in the core and
  is Tore's call.

Round 2 (2026-12-06, rulings R67–R77) acted on four of the report's
proposals; the report's findings 1, 2, 4 and 22 give the counts.

- ~~Finding 1(a): no 'statistical' band at the table top without a noise
  reference.~~ **Done (R67):** such a band is 'noise' ("noise, no modes,
  or a high overlap"); 38 line-bands and 7 pooled bands on the lab data.
  Cost: on synthetic transfer data 3 of 30 seeds at m = 3, R = 10 read
  'noise' (the transfer statistic reaches the table top by m ≈ 3).
- ~~Finding 2(a): 'undecided' when the m interval reaches below
  `SEPARATE_M`.~~ **Done (R68, R69).** At R = 10 most synthetic bands
  with a variance m are now 'undecided'; the acceptance file counts
  'statistical' or 'undecided' for its seed minimum (R74), so it no
  longer bounds how often an R = 10 band is confidently 'statistical'
  (each case prints the split).
- ~~Finding 2(c): show M only within ×4.~~ **Done (R70,
  `MASS_MAX_SPREAD`):** 98 of 132 instrument masses hidden.
- ~~Finding 4(b): flag a kind between point and transfer.~~ **Done (R71,
  `kind_undecided`):** 21 of 104 lines flagged, but only 2 of the 10
  brake H11 lines (the other eight read 0.56–0.59) and none of the 4 H12
  lines (transfer by name); the other 19 are lines whose kind no name
  states, some perhaps point (the brake disc's three lines read 0.37,
  0.495, 0.80, the pin sets' pattern; beam ch2 0.87). Untested beyond the
  H11 lines, where it catches 2 of 10.
- **Finding 1(b): the noise share from the correlation itself.** The drop
  between lag 0 and the fitted curve extrapolated to lag 0 is the
  uncorrelated part; gate on it as the time-record gate does. This would
  catch the beam above 3 kHz (m ≈ 1, 1/n 28–90 Hz against a mode spacing
  of ~300 Hz), which the table-top rule does not.
- **Finding 2(b): wider averaging bands at small R** (octaves, or a fixed
  bandwidth like Woodhouse & Langley's 1 kHz) when R < ~15, which would
  narrow the m intervals that make most R = 10 bands 'undecided'.
- **Findings 4(a) and 5: let the caller state the kind and the type**
  (the app knows the drive channel), and suggest a transfer FRF's type
  from the modal phase of its strongest peaks.
- **The n route in 'separate' bands near a true m of about 1 (R77).** On
  the canonical calibrated synthetic point FRF (n 0.1 /Hz, η 0.01,
  M 3 kg) the masses the ×4 rule leaves are in 'separate' bands near
  1000 Hz, where the peaks merge and the variance reads m below 0.5:
  3–6 peaks are counted for about 23 modes, so n reads 0.13–0.26 of the
  truth (Re⟨Y⟩ is fine, 0.7–1.5 of expected) and the mass reads low with
  it. The same n is the band's density, so the fix is in n, not in hiding
  the mass.

### Overlap app follow-ups (2026-12-06)

What the overlap app round (`dev/2026-12-06-overlap-app-round.md`) left
open. The stage stays hidden (`?overlap=1`) until Tore has reviewed it.

- **A shared axes component.** `EvidencePlot.svelte`,
  `OverlapChart.svelte` and `PlotSurface.svelte` each draw their own axes
  markup; one component would remove two copies.
- **Figures ignore the chart zoom.** Save Figure on the Overlap stage
  saves the full band range, not the zoomed window.
- **The print path bridges interior NaN runs with a straight line,**
  where the screen breaks the line (`minMaxDecimate`/`buildPlot`).
- **The evidence panels draw in the accent colour,** not the colour of
  the line they show.
- **Every store update rebuilds all five charts.** Derive the η mode,
  the focus and the zoom as primitives so that a change redraws only
  what it affects.
- **A fourth copy of the column-to-channel default.** `fitColumnFor` in
  `webui/src/lib/overlap/payload.ts` rebuilds a fit target's default
  channel list (the input channel skipped) as three other places do;
  consolidate them in one helper.
- **No card-level test** for `OverlapCard.svelte`'s spacing handler (α
  reset on a spacing change) or its no-lines note; the helpers and a
  browser check cover them today.
- **The "faded marker" note is incomplete.** `OverlapView.svelte`'s
  regime key (and the marker table in `docs/web-logger/overlap.md`) does
  not cover the untrusted band-decay ○ or the per-line points behind a
  pooled line, which are drawn faded too.
- **Untested chart rules** in `webui/src/lib/overlap/charts.ts`: the pooled
  mass note, the trusted band-decay ○ and a linear `chartYDomain`.
- **Stop during an evidence load.** `OverlapEvidence.svelte` is then
  blank and silent (no message), and "loading…" can show twice while busy.
- **`pathOf`/`bandOf` in `EvidencePlot.svelte` are pure but untested;**
  move them to `webui/src/lib/overlap/evidence.ts` with tests.
- **The e2e's empty-band walk** (`webui/e2e/overlap.spec.ts`) assumes the
  first empty band it reaches stepping down is not band 0.
- **One whisker rule.** `whiskerEnds` in
  `webui/src/lib/export/overlapFigure.ts` restates `OverlapChart.svelte`'s
  whisker rule, and their degenerate cases differ; lift one rule into
  `charts.ts` for both.
- **Saved figures carry no marker key** (`overlapFigure.ts`): the
  per-chart and stacked figures' legends list only the lines, not ● ○ × +.
  Add marker rows or say so in the docs; a presentation call for Tore.
- **A visit to the Fit stage marks the overlap result stale with no
  change.** `FitCard.svelte`'s `$effect(() => modal.setMt(mt))` writes the
  same object on every mount, and svelte/store notifies subscribers for
  any object value, so `connectOverlapController`'s modal subscription
  (`webui/src/lib/overlap/controller.ts`) fires; the next Overlap open
  recomputes once (usually an engine cache hit). Skip the write when `mt`
  is unchanged, or compare the fit inputs before marking stale.
- **Two weak wiring tests** in `webui/tests/overlap/controller.test.ts`:
  'subscribing is not a change' passes without `quiet` (`calc()` resets
  `stale` first), and the unsubscribe test passes if only `activeStage`
  is unsubscribed. Make each fail without the behaviour it names.
- **Unhide, after Tore's review:** take the stage out of `?overlap=1`
  (the tab in the stage bar), add the two docs pages to the `mkdocs.yml`
  nav and write a CHANGELOG entry (Task 12 of the plan).

## Backlog — hardware, acquisition & the next PC session

- **Hardware lessons learnt** are consolidated in
  `dev/hardware-lessons-learnt.md` (USB audio's host requirements vs a
  DAQ's, the 2i2's Windows behaviours incl. the endpoint wedge, NI
  coercion/overflow facts, and the acquisition-vs-rig diagnosis method).
  **The 2i2 coherence question is CLOSED (2026-09-14, Tore's own
  cross-checks — section 5 of the lessons doc):** the same rig on a
  Mac, in shorter captures on the lab PC, and through a USB NI card on
  the lab PC all gave good data. No software fault and no fault in the
  interface; the lab PCs cannot sustain a long high-rate stream. The
  USB NI path shows the same ceiling as MISSING DATA rather than as
  noise — which is itself the diagnostic: noise-shaped corruption
  points at USB audio, hole-shaped corruption points at the host.
  Retired with it: the 2i2 unit swap and the
  `dev/twoi2_loopback_check.py` converter-vs-link discriminator.
  Still open:
  - Lab PC housekeeping (now the actionable item): free C:, disable NI
    Device Monitor 17, McAfee exclusion for the working folder, more
    RAM.
  - Characterise where the NI "long + decimated + high fs" ceiling
    sits on the lab PC — which of rate, duration and decimation
    dominates — so the envelope is numbers, not "shorter".
  - Live-verify on the PCI-6220: an impulse test now reports
    "triggered" within a poll tick (two-phase NI trigger), and an
    across-sets TF over the 6 s taps averages (rate-jitter tolerant).
  - Round-15 web-UI changes were written on the lab PC without node —
    `npm run check`, vitest and the Playwright Clean Impulse spec on
    the Mac before release (`dev/2026-09-10-round15-lab-feedback.md`).

- ~~**Round-12 lab re-verification (2i2 coherence/zeros fixes,
  2026-08-20)**~~ — **DONE 2026-09-14.** Coherence is good with the
  2i2 on a Mac and in shorter captures on the lab PC; what remained
  was the host-bandwidth ceiling, not the round-12 fixes. Round doc
  with the bench evidence:
  `dev/2026-08-20-round12-2i2-lab-feedback.md`; headless harnesses
  `dev/soundcard_drop_check.py` and `dev/soundcard_load_check.py`.

- ~~**NI recorder: two latent issues mirrored from round-12's
  soundcard fixes, deferred to an NI-live session**~~ — **DONE
  2026-09-04 (round 13)**, and they were NOT benign: the O(buffer)
  shift was the whole cause of the cDAQ lab round's "silent gaps"
  (DAQmx does not stop on overflow — it overwrites unread samples and
  keeps going, so the returned record was time-compressed). Rings +
  overflow counting + the frozen `_open_signature` all landed;
  `dev/2026-09-04-round13-cdaq-lab-feedback.md`, harness
  `dev/ni_drop_check.py`. **Next lab visit checklist is in the round
  doc** (the failing 5 ch × 12.5 kHz × 60 s geometry on the lab
  laptop; the duration / match-capture controls; settings round-trip).
- **Load-sensitive soundcard test**:
  `tests/test_acquisition_cancel.py::TestTwoPhaseArmedWait::test_trigger_state_is_cleared_and_the_buffer_unfrozen_after`
  asserts an all-zero stored buffer after `log_data` while its own
  `_Feeder` thread may still append a chunk between `zero_stored` and
  the assertion; failed once in a full-suite run on the PC
  (2026-09-04), passes alone. Fix: stop the feeder before the buffer
  assertion, or assert only on chunks older than the feeder's last
  append.

- **`select_capture_fs` probe fallback for ladder-less machines** —
  with no native ladder (Windows over RDP hides the endpoints
  `_win_audio` reads) the function answers `'unknown'`, a sub-native
  capture opens the stream AT the target, and WDM-KS refuses
  (-9994). A fallback that probes `check_input_settings` for the
  lowest runnable rate above the target would make 3 kHz deliverable
  there too — and would let `serve._soundcard_candidate_rates` offer
  the decimation targets on its probe branch (currently ladder-gated,
  test-pinned: `test_sub_audio_targets_need_a_known_ladder`).
  Attempted in round-12 but unverifiable: that session's RDP audio
  stack was churning (enumeration reordered twice mid-bench, probes
  answering -9998 for everything). Needs a console session.

- **3c6 station device: 2i2 is the TENTATIVE pick (round 11,
  2026-08-12)** — first lab round found it worked better than the
  U24 XL (wider input range + gain knob; the U24's ±1.9 Vpk ceiling bit
  exactly as the survey predicted, pads not in hand). Firm up after
  the round-11 fixes are re-tested in the lab; if it sticks, the
  stated-gain workflow (NEEDS GAIN calibration status) becomes the
  standard 3c6 flow — consider making `verify_input_scaling` +
  level-check the documented first-day-of-term ritual. Feedback doc:
  `dev/2026-08-12-round11-3c6-lab-feedback.md`.

- **Next Windows/PC sitting — one umbrella, three briefs:**
  1. **Run `dev/2026-08-10-windows-checklist.md`** — NI regression
     DONE 2026-08-11 (PC, 6003 unplugged): `bridge_hw_check.py` 35/35
     (now discovery-driven) + pytest 599/14/0 with hardware live. The
     9234 oversample change is verified (`dev/cdaq_oversample_check.py`
     7/7): alias rejection holds under `'lowest'` (FIR −113 dB at
     1500 Hz, 9234 hardware filter −107 dB at 5900 Hz), and the noise
     cost is only **+3.0 dB in-band PSD** (not the naive 9 dB — the
     delta-sigma floor isn't flat). **Tore confirmed `'lowest'` as the
     DSA default (2026-08-11)** — 3 dB is a small price for 8× less
     capture/decimation work; override per-log with
     `oversample='highest'` for an unusually quiet measurement. Noted:
     a bridge lpf log delivers the DSA-coerced target (2048) where the
     direct path delivers the requested 2000 exactly — self-consistent
     each way, but the paths differ. The checklist's **WASAPI question
     is unresolved and now needs a console session** — see the
     dedicated brief below.
  2. ~~**BLA on NI hardware**~~ — DONE (2026-08-11, console session):
     `bridge_hw_check.py` gained checks F/G/H, **58/58** live on the
     cDAQ-9174 + USB-6212. Measured-x BLA through the bridge is exact
     (G ≡ 1 to 1.1e-16, σ_NL = 0 on the x channel, at a native rate
     AND at the DSA-coerced 8533.33 — the samples-based spec is
     coercion-proof; 9234's second channel at the noise floor).
     **Commanded-x was REFUTED, not verified** — see the "NI
     commanded-x start-sync gap" tracker below; the webui gate is now
     closed everywhere. Optional harness upgrade: wiring 9260 ao1 →
     9234 ai2 would let check F auto-run a true 2-excitation MISO on
     analogue NI hardware (today's MISO evidence is the 2i2 digital
     loopback only).
  3. ~~**Two silent rate paths**~~ — both answered (2026-08-11):
     (a) On Windows a real 2i2 run reports `'unknown'` (no ladder
     published off macOS) at the 48 kHz mix rate — and the measured
     Windows resampler behaviour (design doc §6) makes even a
     genuinely off-ladder request safe there; `bla_soundcard_check.py`
     now prints/checks the `select_capture_fs` reason. macOS keeps
     `'exact'` via native-rate advertising. No preflight change
     needed on this evidence.
     (b) The 9260 coerces AO onto exactly the 9234's own 51200/n
     ladder (8000 → 8533.33; exact at 8533.33 — `bridge_hw_check`
     check H pins it), so a BLA run at the AI-coerced rate keeps
     output_fs == fs physically. ~~STILL OPEN in the general case: an
     ordinary stimulus log at a coercing fs plays the drive at
     shifted frequencies with only a server-console warning~~ —
     **CLOSED 2026-09-04 (round 13)**: `setup_output_NI_nidaqmx` now
     resamples the waveform onto the AO's real `samp_clk_rate`, so
     the drive keeps its frequencies and duration (the early-stopping
     sweeps in the lab file were exactly this). The console note
     still does not reach the browser; harmless now.

- ~~**NEXT CONSOLE (non-RDP) SESSION**~~ — RUN (2026-08-11, console
  login; the 2i2 surfaced on every host API as predicted). Results:
  1. ~~**WASAPI-lie measurement**~~ — ANSWERED, and better than
     feared: **WASAPI/WDM-KS refuse every rate but the 48 kHz mix
     rate** (no silent resample), while **MME/DirectSound accept
     everything but resample well** — fold rejection ≈ −100 dB (at
     the noise floor), droop −0.30 dB at 0.91×Nyquist. No WASAPI twin
     of `_coreaudio.py` is needed; the Windows `'unknown'` path is
     safe in practice. Full numbers + method lessons in the design
     doc §6; reusable harness `dev/windows_resampler_check.py` (9/9).
  2. ~~**Soundcard BLA capture-rate reason**~~ — reports `'unknown'`
     at the 48 kHz native mix rate on Windows (checked in
     `bla_soundcard_check.py`); safe per the resampler measurement.
     **The 2i2 BLA identity run itself is still PENDING on Windows:**
     capture channels 3/4 are SILENT here — the digital loopback tap
     that "just works" on macOS is not wired into the Windows capture
     endpoint. Eliminated by measurement (2026-08-11): endpoint
     volume/mute; the FC2 "Send Direct Monitor mix to Loopback"
     preference (channels 3/4 stay silent ticked or unticked, and
     carry neither playback nor the DM mix — NB if that tickbox ever
     does take effect it is the WRONG source for an identity run,
     since a DM-sourced loopback mixes the analogue inputs into the
     tap; leave it off); a separate loopback endpoint appearing on
     enable (none does); the WDM-KS input pins directly (they refuse
     every PortAudio sample format). SHARPENED by the physical
     loopback test (Output R → Input 1 cable, same sitting): **the
     2i2's Windows RENDER path is dead entirely** — MME and WDM-KS
     play into silence at the jack, WASAPI shared fails to start
     (PaErrorCode −9999), WASAPI exclusive refuses to open (−9996) —
     while every Windows layer above reports healthy (session active
     at 100%, endpoint unmuted, 48 kHz matched in FC2 and Windows)
     and the CAPTURE side is calibrated to 0.1 dB. Survives a USB
     replug and FC2 being closed. So the silent loopback was never a
     routing question: nothing renders at all. Verdict: broken
     Focusrite driver install (render half) → reinstall FC2/driver
     from Focusrite (after one full PC reboot for luck), then run
     `dev/bla_soundcard_check.py` (identity via the tap, if it
     appears) and the Output-R→Input-1 knob calibration + analogue
     SISO BLA (`scratchpad` scripts from 2026-08-11 are the
     template). NB Output R = Output 2 = playback channel index 1;
     L = Output 1. The output knob's effect is uncharacterised until
     playback works (published ceiling: 16 dBu ⇒ 6.91 V pk at max).
  3. ~~**2i2 calibrated-volts re-confirm**~~ — CONFIRMED on Windows
     to **−0.108 dB** (2.4692 V measured vs 2.500 V, Rigol 1 kHz
     5 Vpp, 9 dB Line), identical on MME and WASAPI — matches the
     Mac's 0.10 dB. NB the Rigol is NOT USB-connected, so the SCPI
     route for `verify_input_scaling` stays untested; the manual
     known-level flow is exactly what this session exercised.
  4. ~~**`_soundcard_specs` profile match on Windows**~~ — FIXED:
     `device_profile()` takes a `neighbours` list; the generic
     Windows endpoint names resolve through the WDM-KS twin
     (`wc4800_8219` embeds USB productId 0x8219, the stable key),
     vendor-gated and single-candidate-only. Loopback warning +
     calibrated volts + serve capabilities all fire on Windows now.
  5. ~~**Windows sanity (checklist §5)**~~ — all pass.
  **New Windows finding — mono capture is a downmix:** `channels=1`
  on any shared-mode endpoint delivers (ch1+ch2)/2, silently −6 dB
  on a single-input calibrated measurement (pinned in
  `windows_resampler_check.py`). pydvma defaults channels=2, but a
  deliberate 1-channel soundcard log on Windows hits it — consider
  capturing ≥ 2 and slicing, or a warning, on the Windows soundcard
  path.

- **NI commanded-x start-sync gap (was: "cDAQ commanded-x is refused,
  conservatively" — now measured, and it is not just the cDAQ).**
  2026-08-11 hardware run (`bridge_hw_check.py` check G): a routed AI
  sample clock locks the RATE but each capture is a window of the
  free-running AI stream, so the AO start lands on an arbitrary tick
  — the per-capture phase is RANDOM on the 6212 exactly as on the
  cDAQ (commanded-x |G| collapses to ~1/√M ≈ 0.43 at M=4 with
  σ_NL ≈ 2.4·|G|, through a loop measured-x resolves to 1 to 1e-16).
  The webui commanded-x gate is now closed on EVERY path
  (`BLA_COMMANDED_X_START_SYNC_PROVEN` in
  `webui/src/lib/stores/bla.ts`). Reopening it — and lifting the cDAQ
  exclusion — is the same piece of work: start AO and AI off one
  shared start trigger (or restart the AI task armed on the AO start)
  and prove a fixed offset with check G's measurement, which is
  purpose-built to flip when this lands. Measured-x is unaffected and
  remains the (only) NI BLA mode.
- **Input-scaling verification tool ("calibration against a known
  source")** — the Python helper is **DONE**: `dvma.verify_input_scaling`
  (`pydvma/verify.py`) plays/commands a known-RMS tone and compares the
  measured volts against it, via a robust windowed-periodogram tone
  estimator (immune to broadband noise / other tones); `source='loopback'`
  plays the tone itself (absolute on NI's calibrated AO→AI path, chain-
  consistency-only on a sound card — prints a warning, doesn't refuse);
  `source=RigolDG1022Z(...)` commands an external SCPI generator instead
  (`pydvma.verify.RigolDG1022Z`, pyvisa-based, VRMS unit mode) — the only
  way to verify a sound card whose loopback is DIGITAL (e.g. the 2i2's
  inputs 3/4, which copy the output stream pre-preamp and so can't see
  the analogue input gain at all). Idea from the 3C6 lab's `check_setup`
  level meter (divc_labs repo), which checks levels against a target
  band but cannot verify absolute scaling without a known source.
  Remaining, all webui/GUI follow-ups (YAGNI'd this round — no hardware
  on the Mac to test them against):
  (a) a Setup "Verify input scaling" button for the NI-loopback path
  (the webui can already drive AO, so this needs no new bridge op —
  just wiring the existing capabilities together in the UI);
  (b) a bridge-gated Rigol variant — the browser cannot reach VISA/USB
  instruments, so this needs a `pydvma-serve`-side op plus capability
  gating (only offer it when the server process can import `pyvisa`
  and finds a DG1xxx).
  **Live-verification status (2026-08-11 PC session):** the underlying
  NI loopback path is proven (bridge_hw_check F/G/H, 58/58) but
  `verify_input_scaling` itself hasn't been run against hardware; the
  Rigol SCPI route is UNTESTED because the bench Rigol has no USB
  cable connected (the manual known-level flow it automates was
  exercised instead — 2i2 calibrated volts confirmed to −0.108 dB);
  the 2i2 absolute check waits on the Windows driver reinstall.
- **Device identity on the Python path** — the webui now re-resolves
  devices by NAME when PortAudio indices shift mid-session, but
  `MySettings(device_index=…)` in a notebook is still positional;
  consider accepting a device name there too. Same gap for the 2i2
  loopback-channel warning (Setup shows it; the Python path has no
  equivalent).
- **`_soundcard_specs.PROFILES` has two entries** (Scarlett 2i2 4th
  Gen; ESI U24 XL, first FIXED-GAIN profile, 2026-08-11) — add
  interfaces as they are characterised. XR18 next per the agreed
  lineup.
- **U24 XL follow-ups** (bench + landing 2026-08-11,
  `dev/2026-08-11-u24xl-bench.md`; Windows round 2026-08-12,
  `dev/2026-08-12-u24xl-windows-bench.md`):
  - ~~**Windows enumeration name unknown**~~ — DONE 2026-08-12. It
    carries the model: `Line (U24XL with SPDIF I/O)`, matching the
    existing profile DIRECTLY on all four host APIs (no product-id
    token needed, unlike the 2i2). `fixed_gain` True, `VmaxSC` 1.8819 V.
  - ~~**Absolute calibration against an independent source**~~ — DONE
    2026-08-12 against the Rigol DG1022Z (1 kHz, 3.000 Vpp, high-Z):
    true full scale 1.9036 Vpk, i.e. **+0.10 dB vs ESI's +4.7 dBu
    spec**; implied clip 3.81 Vpp, bracketed by Tore's LED observation
    (3 V clean, 4 V clipped). Through pydvma: −0.114 dB;
    `verify_input_scaling` PASS at −0.15 dB. Apple's 1.000 Vrms
    assumption is now corroborated, not load-bearing.
  - ~~**U24 XL-alone noise floor**~~ — DONE 2026-08-12 via the
    unconnected right channel (WDM-KS, 24-bit, gain 0): **−96.1 dBFS**
    (20 Hz–20 kHz, 48 k) / −92.4 dBFS (44.1 k) — the box is ~16 dB
    quieter than the Mac round could see, so its ~12.8 ENOB figure was
    the Mac's headphone amp, not the ADC (≈15.5–16 bits really). NB
    48 k is 3.7 dB quieter in-band than 44.1 k; and the Rigol at 3 Vpp
    floors at −73.8 dBFS, dominating the converter by 23 dB.
  - **PIN THE WINDOWS ENDPOINT VOLUME** (new, 2026-08-12 — the one real
    gap this round found). Windows exposes the SAME digital gain via
    `IAudioEndpointVolume` on the Line endpoint: **−40..+12 dB**,
    0.5 dB step. Measured digital beyond doubt — SNR flat to 0.03 dB
    over 20 dB of attenuation, and the UNCONNECTED channel's floor
    tracks the setting in both directions. (`QueryHardwareSupport =
    0x3` is not a contradiction: it means the endpoint owns the
    register rather than the Windows engine scaling in software, and
    says nothing about which side of the converter it sits on.)
    ~~DONE 2026-08-12~~ — new `pydvma/_win_audio.py` (raw ctypes COM,
    no pycaw/comtypes, mirroring `_coreaudio`'s interface) plus
    `streams._volume_backend()`, so `Recorder._pin_input_volume` takes
    either platform module. Hardware-verified: −12 dB, +6 dB and a
    mismatched {−3.0, +7.5} each pinned to 0 dB for the capture and
    restored exactly on `end_stream`.
    STILL OPEN: surface the slider trap in the UI — scalar 1.0 is
    **+12 dB** and 0 dB sits at 63% of travel, so "turned up" is the
    resting state; and because the gain is post-ADC, attenuating a
    clipped capture HIDES the clipping from the level meter (10% FS
    peak, still 45% flat-topped).
  - ~~**`max_input_fs` lies on Windows MME/DirectSound**~~ — DONE
    2026-08-12. Reported **192000** for the U24 XL's MME and
    DirectSound endpoints; the MME endpoint is `sd.default.device[0]`
    here, so the digital-LPF oversample path would have requested
    192 kHz. PROVEN fake: above 22 kHz (the 44.1 kHz endpoint Nyquist)
    every 2 kHz band reads an identical −110.1 dBFS at 96 k / −113.1 at
    192 k — exactly −3 dB for 2× the rate, i.e. one fixed dither power
    spread wider, not converter noise. Even plain `fs=48000` on MME is
    resampled from 44.1 k. Fixed by giving `native_input_rates` a
    Windows answer (`_windows_native_rates` probes a WASAPI-exclusive
    or WDM-KS twin — host APIs that refuse rather than convert);
    `max_input_fs` now reports 48000 on all four.
  - **No Windows host API is best at everything** (new, 2026-08-12) —
    **WASAPI exclusive** reproduces the Mac's full CoreAudio ladder
    (8/16/32/44.1/48 k — exclusive mode cannot resample, so the low
    rates are real) but PortAudio negotiates it to **16 bit**;
    **WDM-KS** delivers a **24-bit** word but refuses everything below
    44.1 k; WASAPI shared is 24-bit locked to the control-panel rate;
    MME/DirectSound are 16-bit AND fabricate rates — and MME is what
    pydvma defaults to. Worth deciding a documented preference order,
    and whether to expose the host API in Setup at all.
  - ~~**Anti-alias tracking unverified on Windows**~~ — DONE
    2026-08-12 with the Rigol at 5 kHz (a 1 kHz tone is degenerate for
    this test at fs = 8000: every harmonic aliases onto another
    harmonic). At fs = 8000 the out-of-band 5 kHz is **75 dB down** at
    the 3 kHz fold frequency — rejected, not folded — and at
    fs = 16000 it is present in band at −0.1 dB. The 75 dB is
    source-limited (−82.6 dB of 3 kHz distortion residue exists at full
    bandwidth), so it is a lower bound. Absolute scaling at 5 kHz also
    came out at −0.12 dB, matching the 1 kHz result to 0.01 dB.
  - ~~**`device_index` is not stable on Windows**~~ — DONE
    2026-08-12. The WDM-KS block reordered between two enumerations
    minutes apart with no hardware change and the same device count
    (U24 XL Line 36 → 27; an index-23 lookup returned a Realtek
    endpoint). The bridge had re-resolved by name since 2026-08-10 but
    the Python/CLI paths had nothing. Lifted to
    `streams.resolve_device_index`, applied in `start_stream`, with
    `serve.py` delegating. Name alone is NOT enough on Windows —
    PortAudio lists one box once per host API with the SAME name, so a
    name-only match found four candidates and gave up — hence the
    identity is (name, host API); `MySettings` gained `device_name` and
    `device_hostapi`, both self-populating after the first capture.
    The user-facing SELECTOR landed too — see the item below.
  - ~~**Cross-platform device + fs UX**~~ — DONE 2026-08-12, in
    `pydvma/devices.py`. `list_available_devices()` and
    `pydvma-serve --list-devices` are the pre-choice step: one block per
    PHYSICAL device, backends ranked with the recommended one marked,
    the hardware's rate ladder shown separately from what each backend
    actually delivers, and an explicit calibration status
    (CHARACTERISED / NEEDS GAIN / uncalibrated) so an assumed voltage
    scale can never pass for a known one. `MySettings(device='U24XL')`
    selects by name, picks the backend for the requested fs (fs=8000
    moves off WDM-KS onto WASAPI and says why), and refuses to guess
    between two real devices — with one reported tie-break, auxiliary
    endpoints (S/PDIF, Stereo Mix) losing to the analogue input. Setup
    shows one row per device with an "all backends" escape hatch, plus
    the calibration line. Docs in `docs/user-guide/acquisition.md`.
    Cross-OS name portability landed too: the same box has a DIFFERENT
    name on each OS (U24 XL is `U24XL with SPDIF I/O` on macOS vs `Line
    (U24XL with SPDIF I/O)` on Windows; the 2i2 is generic `Analogue 1 +
    2 (Focusrite USB Audio)` on Windows, which does not contain the
    model at all), so `devices.resolve` now falls back to matching the
    `_soundcard_specs` PROFILE LABEL — `device='ESI U24 XL'` resolves on
    either machine, ignoring case and punctuation, reported in the note,
    and only tried when the raw name misses.
  - ~~**Input dropdown lists output-only devices**~~ — DONE
    2026-08-12. `enumerateInputDevices` now skips endpoints whose
    `max_input_channels` is 0 (and only when the server actually sent
    the counts, so an older bridge keeps the flat list). Setup's input
    selector went 38 rows -> 11 on this bench.
  - **Output-side calibration not attempted** — output volume
    (−55..0 dB digital) is not pinned and `output_VmaxSC` is not
    derived from `max_output_dbu` (+6.9 dBu); worth doing if the U24
    is ever the stimulus source, and would make the loopback
    `verify_input_scaling` an absolute check.
  - **S/PDIF input source selector** is software-settable — a TOSLINK
    loop would give the U24 a cable-free digital self-test like the
    2i2's loopback channels (`'ssrc'` CoreAudio property, not used by
    pydvma yet).
- **IEPE auto-detect via bias-voltage probe** — enable 2 mA excitation
  and read the DC bias before AC coupling to classify what is
  connected (~24 V open / 8–14 V IEPE / ~0 V low-Z) so
  `iepe_excit_current_A='auto'` can configure each 9234 channel.
  Sensitivity still has to be entered manually.
- ~~**TEST THE ESI U24 XL**~~ — DONE 2026-08-11 (same day), via the
  Mac-jack loopback instead of the Rigol: +4.7 dBu fixed full scale
  confirmed to 0.07 dB, profile + fixed-gain VmaxSC auto-derivation +
  bit-depth/volume pinning landed, `dev/u24xl_hw_check.py` 13/13.
  Decision: the U24 XL IS the 3C6 station-box candidate — see
  `dev/2026-08-11-u24xl-bench.md` and the follow-ups item above (the
  Rigol absolute check remains queued there).
- **`streams.max_input_fs` still has no direct unit test** — the
  `select_capture_fs` tests cover the adjacent logic but not this.
- **Scarlett gain control is a dead end — do not re-investigate.** No
  CoreAudio HAL properties on the input scope; Focusrite Control 2's
  AES70/OCA server gates its object tree behind an authenticated
  x25519 pairing agent needing a human in FC2; the USB interfaces are
  exclusively owned by `usbaudiod`. `Mathieu2301/Focusrite-Control-API`
  targets FC1 (3rd gen) and exposes Air/Inst/LED but not gain.
  **Windows confirmation (2026-08-11, 2i2 4th Gen on the PC):** FC2's
  OCA server IS connectable here — OCP.1 binary over a plain WebSocket
  on `127.0.0.1:58323` (port 58322 is a sibling HTTP server that 404s),
  no TLS/auth to open the socket. But the tree is gated identically:
  RootBlock (ONo 0x64) has a single member, an `AuthenticationAgent`
  block (ONo 0x1000, proprietary Focusrite class 1.2.65535.0.4878.1);
  `GetMembersRecursive` and the agent's `GetMembers` both return
  `NotImplemented`, and every standard AES70 manager except
  SubscriptionManager (ONo 4) answers `BadONo`. So no gain/Air/Inst/48V
  object is addressable without completing the agent's pairing (human
  approve-in-FC2), exactly as macOS. The Windows-native audio route is
  also closed: the 2i2 inputs surface only via WDM-KS, and Core Audio's
  MMDevice enumerator returns **0 capture endpoints** under RDP, so
  there is no `IAudioEndpointVolume` hardware slider to read/write — and
  this is why the §3 WASAPI-lie question cannot be measured from an RDP
  session (no shared-mode WASAPI endpoint for the 2i2; needs a console
  login). Only pairing-free readable facts: serial `S2J525A573389F`,
  productId 33305 (0x8219). Probe script: not kept — one-off.
- ~~**Bridge soundcard OUTPUT path is broken two ways**~~ — FIXED
  2026-08-18 (Mac + 2i2 4th Gen live). (a) An unset
  `output_device_index` now follows the capture device whenever it can
  play (`options.py`; microphone-only inputs keep the default-output
  fallback), and (b) a same-device capture+stimulus runs as **one
  full-duplex `sd.Stream`** (`streams.Recorder.init_stream` +
  `setup_output_soundcard` routing playback through the capture
  stream's own output side). Root cause of (b) was confirmed
  environmental, not a pydvma regression: raw sounddevice shows the
  running input stream's callback now dies permanently the moment a
  second stream opens on the same device (PaMacCore err=-50) — worked
  2026-08-10, broken by 2026-08-17, and the change tracks the
  **Focusrite Control 2 install (10 Aug) + self-update (12 Aug,
  confirmed by Tore)**, not the OS (no macOS update since 30 Jun, no
  reboot since 26 Jul, sounddevice unchanged since Oct 2025; persists
  with FC2 quit → likely a flashed 2i2 firmware change, possibly
  device-specific). Bonus from the duplex
  path: bridge **cancel stops a soundcard stimulus mid-play** (the
  playback wait polls the cancel event; measured 0.49 s release
  through /ws). Unit-tested with a mocked sd
  (`tests/test_soundcard_duplex_output.py`, 20 cases) and
  live-verified: direct path 6/6, /ws bridge 10/10 (incl.
  mid-stimulus cancel + monitor restore after capture),
  `bla_soundcard_check.py` identity G ≡ 1 to 4e-17 through the duplex
  stream.
- ~~**2i2 4th Gen physical loopback cable is ~-27 dB down**~~ —
  ANSWERED 2026-08-18: it was the **output volume knob**, not the
  cable. With the knob at full the Out L → In 1 cable delivers −3.0 dB
  relative to the played level (digital loopback = 0.0 dB exactly).
  The analogue loopback is now a usable second self-test path;
  the digital loopback (channels 3/4) remains the knob-independent
  one. NB `dev/bla_soundcard_check.py`'s "open-input response" check
  now reads the cable's signal on ch1 and reports one expected FAIL
  while the cable stays plugged in.
- **Lab-testing period (Tore, days/weeks)** — real structures, real
  measurements; expect feedback-driven fix rounds. Newest surfaces to
  exercise: the Nonlin/BLA stage, Setup level check + gain-derived
  volts, shared-pole fitting, Best-match / x(iω) scaling,
  freq-navigator. `data/examples/` has the two real regression files;
  `dev/bridge_hw_check.py` is the reusable headless NI harness to run
  after any acquisition-path change.

## Old-logger (V2.9a) feature review list (round-7f survey)

The recovered MATLAB source of the original JW/Tore logger was surveyed
on 2026-07-09 (Tore's OneDrive, "…Pen Drive History IV/Data logger
V2.9a"; full inventory in `dev/2026-07-09-round7-feedback.md`). Worth
considering, in rough priority:

1. **Grid / roving-hammer TF logging** (`gridlog*.m`) — measurement
   grids with next-point prompting and per-point re-log; the
   acquisition side that feeds **mode shapes** (ties into the parked
   mode-shape plotter thread).
2. **Legacy modal-parameter file import** — the old logger saved
   `md_param` (n×4: f, Q, |A|, arg A) `.mat` files; a ~30-line importer
   maps them onto `ModalData`. Valuable if archived `_param.mat` files
   still matter.
3. **"Add/edit a mode by hand" reconstruction authoring** (`reconpar`
   family) — type f, Q, amplitude-in-dB to add or tweak a mode without
   refitting; a nice manual authoring loop on top of the fits.
4. **Compensate time delay** — multiply a channel by `exp(-i·2πf·τ)`
   (vibrometer / instrumentation phase cleanup). Tiny and useful.
5. **Digital filtering from fitted modes** — per-mode filter
   coefficients to isolate one mode's time-domain contribution.
6. **RFP (rational-fraction-polynomial) fitting** — an alternative
   fitter family; useful cross-check for overlapping modes.
7. **Auto-identify TF measurement type** — infer disp/vel/acc from the
   fitted-phase deviation (the ⚠ flag's data) and suggest the type
   that minimises it. Natural extension of the phase-significance flag.

Covered already: measurement-type exponent (Fit card's TF type =
`ipower`), (iω)^p display transform, sweep logging, impulse cleaning
(`hammerclean`), decay fits. Low value (research-specific): cepstrum
sonogram, Signal Wizard export, bowed-string/musical-acoustics extras.

## Release & sustainability admin (Tore's threads)

v2.0.0 shipped 2026-07-08 (PyPI + tag + GitHub release); v2.1.0 is in
flight (see CHANGELOG.md). Remaining admin, no deadlines:

- ~~**Zenodo DOI**~~ — DONE (2026-08-11): the GitHub–Zenodo integration
  is enabled (future releases archive automatically), v2.1.0 is
  archived, and the concept DOI **10.5281/zenodo.21888383** is in
  `CITATION.cff`, `.zenodo.json` metadata, and the support page. This
  unblocks the JOSS submission.
- **Cambridge Enterprise conversation** — required before any payment
  route for the institutional-supporter tier; until then the support
  page's contact-email route stands. When a route exists, add it to
  the support page (and optionally `.github/FUNDING.yml`, which today
  only links the Sponsor button to that page — no payment links).
- **JOSS paper** — Tore is authoring it personally; the draft +
  submission checklist live in his OneDrive
  (`…/Projects/2026_pydvma_paper/paper`; ORCID already applied).
  Outstanding: Zenodo DOI, word-count check, submit at joss.theoj.org.
- **Release artifacts note** — `dist/` (gitignored) holds local build
  artifacts; pre-2.0 builds were moved to a scratchpad and are
  recoverable from PyPI if ever needed.

## Housekeeping (smaller open items)

- **Finish the docs accuracy audit** — the Qt pages were corrected
  when the GUI was removed; the rest of `docs/` still deserves a
  page-by-page cross-check against real behaviour (several pages were
  originally Claude-generated).
- **Test-suite tail** — beyond the bug-pin cases already landed:
  broader `modal.py` multi-mode synthetic fits, `datastructure.py`
  save/load and list ops, and `file.py` `.npy` / CSV / MATLAB import
  round-trips.
- **Import-time / structure cleanup (remainder)** — cache lazy imports
  in `pydvma/__init__.py.__getattr__` (`globals()[name] = ...`);
  silence the `DeprecationWarning: __package__ != __spec__.parent`
  from `_ni_device_specs.py:227`; fix the copy-paste docstrings on
  `DataSet.calculate_tf_set` / `calculate_cross_spectrum_matrix_set` /
  `calculate_tf_averaged` (all three still say "Calls calculate_fft").
- **`streams.py` singletons** — the module-level recorder globals
  (`REC` / `REC_SC` / `REC_NI` / `REC_MOCK`) and `start_stream`
  re-`__init__` are fragile; pass recorder instances explicitly. (The
  mocked harness now guards the behaviour.)
- **Centralise optional hardware imports** — a small `_hardware.py`
  that does the `sounddevice` / `nidaqmx` try-imports once and exposes
  flags + handles, instead of the scattered try/except in `streams.py`
  / `options.py`.
- **Better output-signal control** — offset, ramp, and save/reload of
  signal definitions (the web logger covers type / amplitude / band /
  sweep; the BLA multisine spec is save/reload-able via `.bla` meta).
- ~~**Repo-root cleanup**~~ — DONE 2026-09-29: the six docs-about-docs
  files, `docs/README.md` and `logger.yml` are deleted; the repository
  map and docs-build gate now live in `docs/contributing.md`. Still
  undecided: the Qt-era notebooks `sample.ipynb`,
  `pydvma_template_backup.ipynb` and `pydvma_template_demos.ipynb`
  (unreferenced; the demos one has personal OneDrive paths).

## Deferred / low-urgency (no blockers)

- **Mode-shape plotter, MAC helper, ODS plotter** — teaching-useful,
  not urgent. Starter recipes in `dev/mode-shape-sketches.md`.
- **Large-data / streaming acquisition + big-file storage** —
  `scipy.fft` `workers=-1`, optional `pyfftw`, and a chunked/streaming
  cross-spectrum path for recordings that don't fit in RAM; the
  `.dvma` manifest already reserves a `storage` field as the versioned
  hook for an HDF5/Parquet backend. Pick up when a real "too big"
  workload appears.
- **BLAS thread-pinning for small-matrix workloads** — mostly
  user-side; scope `threadpoolctl.threadpool_limits(1)` around the
  modal-fitting loops if batch fitting ever shows jitter. Diagnosis in
  `dev/python_blas_threading_note.md`.
- **Review `multiply_by_power_of_iw` initialisation** (`analysis.py`
  ~63–91) — correct today but fragile if `channel_list` semantics
  change.
- **ML plugin as a separate repo** — keep the core dependency-light;
  the natural open-core seam.

## Parked (other repo)

- **Teaching notebooks / labsheets for the `.dvma` era** — the 4C6
  labsheets live in a separate repository; update the "you should have
  a `*.npy` file" wording there before October.

---

Everything checked off across the June–August 2026 work — the analysis
speedups, the `nidaqmx` migration, the whole web-logger build, the
`.dvma` format, the Qt removal, the Scarlett capture-rate arc, and the
Schoukens BLA arc — is recorded in the git history and in `dev/`. This
file deliberately no longer duplicates it.
