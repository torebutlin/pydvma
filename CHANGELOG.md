# Changelog

All notable changes to pydvma are documented here. This project
follows [semantic versioning](https://semver.org/).

## Unreleased

### Added

- **Beta stages are marked.** A stage that works but is not yet fully
  tested carries a small **beta** mark in the stage strip and a "not fully
  tested" line on its card; **Nonlin** is the first. A stage not yet ready
  for general use stays out of the strip unless the app is opened with
  `?beta=1` in its address, which `pydvma-serve --beta` and
  `dvma.launch(beta=True)` add for you.

## 2.10.0 — 2026-11-30

A round of lab feedback on the web app and the damping fits. Plots now
choose their tick numbers and grid lines from the room they have: a log
frequency axis from 1 to 24 kHz reads 1, 2, 5, 10, 20 kHz with lines at
every 2–9, and a **grid − / +** control in the plot toolbar makes the
grid coarser or finer. **Save Figure** writes publication figures, laid
out for a printed width with the font embedded. Each line's colour and
thickness can be picked from its tray card, and a new set no longer takes
a colour already on screen. The damping fits stop where a decay meets the
noise, so their numbers change. Minor rather than patch: `pydvma.analysis`
gains public names (`DECAY_NEEDS_DB`, `DECAY_DROP_RANGE`,
`DECAY_FLOOR_MARGIN_DB`, `DECAY_TAIL_FRACTION`, `CWT_DAMPING_END_SCALES`)
and new damping outputs, and the damping band CSV gains columns. Upgrade
with `pip install --upgrade "pydvma[serve,soundcard]"`; the lab PCs
re-run their Setup bat as administrator.

### Changed

- **Axis ticks and grid are chosen from the room the axis has.** A 4C6
  student reading a PSD on a log frequency axis from 1 to about 24 kHz
  asked for lines at 2000, 4000, 6000; the plot labelled only powers of
  ten, and the saved figure labelled 1000 and 10000 with one grid line.
  - **Log axes** of a decade or more label 1, 2 and 5 times each power of
    ten where they fit, with fainter unlabelled grid lines between. A log
    window under one decade uses 1-2-5 steps. Linear axes use 1-2-5 steps
    whose count follows the axis length; phase uses degree steps.
    Labels never overlap.
  - **Units:** a frequency axis reaching 10 000 Hz or more shows kHz
    ("Frequency (kHz)"), and a time axis whose whole range lies within
    0.1 s of zero shows ms ("Time (ms)"); both depend only on the range
    shown, so a saved figure uses the same unit as the screen. The
    toolbar's typed limits are labelled `x (s)`, `x (Hz)`, `y (Hz)` and
    `freq (Hz)`, and stay in Hz and s.
  - **Save Figure** lays its ticks out at its printed width instead of
    reusing the screen's, so narrow figures no longer have colliding
    numbers. A y-axis end number that would touch the first or last x
    number in a corner is dropped (its grid line stays).
  - On screen, labelled grid lines are slightly stronger than before; the
    in-between lines keep the old faint colour.
  - The damping charts get the better ticks. The Live scope and the
    frequency navigator strip are unchanged.

- **Damping fits stop where the decay meets the noise, so their numbers
  change.** The logic is the 4C6 reverb app's (vibration_apps
  `decay.js`), after the 4C6 notes 4.13.
  - **By band:** `calculate_damping_by_band` integrated each band's
    Schroeder curve to the end of the record, so the noise after a decay
    counted as decay. A band whose decay ended well before the record read
    a T60 many times too long. On a 4C6 hammer record the 1 kHz octave read
    18.4 s; its modes put it at about 2–4.6 s, and it now reads 2.4 s. Each
    band's curve now stops at its noise floor and adds back the decay's own
    energy beyond it.
  - **Trust flags:** EDT, T20 and T30 are flagged when the band doesn't
    support them: `range` (the decay starts under 20/35/45 dB above the
    noise), `short` (shorter than the band filter's ringing) or `bent`
    (the line doesn't follow the curve). T60 is the first trusted of T30,
    T20 and EDT, and NaN when none is. Bands holding no mode now read NaN
    where they used to read 1–30 s.
  - **New outputs:** `noise_db`, `range_db`, `cut_time`, `EDT_flag`,
    `T20_flag`, `T30_flag`, and `band_data[i]['cut_t']`.
  - **Start:** with no pretrigger and no start time, the band fit starts at
    the impact (the loudest sample plus 2.3 ms), not at t = 0.
  - **Peaks (STFT and CWT):** each mode is fitted with a straight line
    only while it stands more than 10 dB above its own floor, instead of a
    decay-plus-noise model over the whole record. That model's free noise
    level could land far below the real floor and fit the tail as decay.
    Qs of fast or noisy modes move by a few per cent: the Q error's 90th
    percentile over 30 synthetic records fell from 10–14 % to 6–8 %. A mode
    with fewer than three frames above its floor is no longer fitted (it
    stays a candidate peak). Fits gain `noise`, `t_cross` and `range_db`.
  - **In the app:** the band table greys untrusted values, with the reason
    on hover. The EDC chart marks where each curve stops. The band CSV
    gains `range_dB`, `cut_s` and the three flag columns.
- **Best Match takes its reference by card.** The TF card's **ref ch**
  (a channel of whichever set the dataset list showed, never named) is
  now **ref TF**, which lists the transfer functions by the name of
  their data card in the tray (`card · ch_2/ch_0` when a card has
  several). The reference is never changed: it used to be rewritten with
  its own factor, which also turned a TF that followed its channel
  calibration into one with a fixed factor.
- Best Match asks first only when a transfer function it rescales
  already reads at a calibrated level. The prompt names the reference
  and says it stays as it is; it used to say the reference's own
  factor would be replaced. The result message reads
  `Best match onto <reference>: <card> ×f` and no longer lists the
  reference's ×1. With only the reference loaded it says there is
  nothing to rescale.
- **Save Figure writes publication figures.** It used to save a scaled
  copy of the plot on screen: at A4 text width its type printed at about
  4 pt, and its size followed the browser window. The figure is now laid
  out again for a printed width, 160 mm by default and set in the Export
  stage (quick picks 90, 140, 160 and 190 mm), in STIX Two Text with
  10 pt axis labels and 9 pt numbers and legend. Its shape follows the
  plot type: 16:9, Bode 4:3 (magnitude over phase) and Nyquist 1:1; it
  grows taller only when a long label or a big legend needs the room, and
  the save message says so. The PNG is 600 dpi and tagged 600 dpi, so Word
  and LaTeX place it at its printed size; the PDF is vector with the font
  embedded, so γ and superscripts such as m/s⁴ print. The legend sits
  where it does on screen, inside the axes, or below them when it is too
  big for the plot. The damping panel's three charts save the same way,
  with their legends, and the energy-decay chart marks each band's cut,
  as on screen.

### Added

- **A grid control per view:** **grid − / +** in the plot toolbar steps
  coarse, auto (default), fine, finest; click the level word to return
  to auto. It acts on both axes, survives zoom, pan, auto-fit and
  lin/log, lasts for the session (not saved in the file), and Save Figure
  draws the same level. On the Sonogram only the labels change.

- **Double-click a line to show or hide it outright.** In the legend, and
  on a channel's row in the tray, a single click still cycles on, faded,
  off; a double-click now goes straight between shown and hidden, so one
  line can be flashed on and off to compare it with the others (lab
  feedback). A faded line counts as shown.
- **Pick a line's colour and thickness.** The **⋯** at the right of a
  set's tray card opens a small pop-up: for each line, one of the app's 12
  colours and thin, normal or bold, plus **Reset to automatic**. The plot,
  the legend and saved figures follow; a modal fit's lines take their
  measured line's colour. The choices are saved with the set in the
  `.dvma` (`ui.line_colors`, `ui.line_widths`, which Python ignores), so
  a reload or a restored session keeps them. No dashed option: dashes
  mean coherence and fit lines.

### Fixed

- **A new set could take the same colours as a set already on screen**
  (4C6 lab). Colours were handed out by counting the lines in the tray,
  so after a delete the next set reused a surviving set's colours: log A,
  log B, delete A, log C, and C was drawn exactly like B. A new set now
  takes the colours fewest lines are using, so no two lines share one
  until there are more than 12. A file with nothing deleted opens in the
  same colours as before.
- A TF-only set (opened from a file with no time data) now gets its
  renamed channels back when the file is reopened; they were saved but
  not read.

- The legend's corner presets (SE by default) sit inside the axes, 8 px
  clear of the frame, instead of over the corner tick numbers. A dragged
  legend may still sit over the margins, but it stays inside the plot.
- The coherence axis label on the right of the TF view is no longer cut
  off at the plot's edge.
- On a Bode plot with coherence shown, the phase pane now lines up with
  the magnitude pane: a frequency sits at the same place in both, and
  both have the same frequency labels.
- A figure save that wrote its PNG and then failed on the PDF now says the
  PNG was saved, instead of reading as though nothing was written.

## 2.9.1 — 2026-11-09

Two small changes to the web app: the stage tabs follow the order of a
measurement, and the Audient iD44's pad tick is labelled **−10 dB**, as on
its front panel. Upgrade with `pip install --upgrade
"pydvma[serve,soundcard]"`; the lab PCs re-run their Setup bat as
administrator.

### Changed

- The stage tabs follow the order of a measurement: Setup, Live, Acquire,
  Time, Frequency, TF, Fit, Sonogram, Nonlin, Export. Live now comes
  before Acquire, to check the signal before recording, and Fit sits
  next to TF.
- Setup's per-channel **pad** tick is now labelled by what the front panel
  calls it, **−10 dB** on the iD44, and the calibration messages say
  "−10 dB switch". The Python setting is still `input_pad`.

## 2.9.0 — 2026-11-09

Support for the Audient iD44 audio interface with measurement
microphones, and the standard acoustic tools that were missing: sound
pressure level in dB re 20 µPa, A- and C-weighting, octave and
third-octave bands, calibration from an acoustic calibrator, and a
calibration that carries over to later recordings. Any interface can now
state its gain per channel. Recordings of several minutes now work
through `pydvma-serve`. Also fixes the web app's results in Safari after
loading a large file. Upgrade with `pip install --upgrade
"pydvma[serve,soundcard]"`; the lab PCs re-run their Setup bat as
administrator.

### Added

- **Audient iD44 (MkII) support, and acoustic measurements.** pydvma now
  knows the iD44: four analogue inputs with their own preamps, sixteen
  optical (ADAT) inputs and the two loop-back inputs, the mic, line and
  DI input levels, the gain ranges and the −10 dB pad (Audient's manual,
  checked on a unit: see the new **Acoustic measurements** page of the
  docs). Choosing it in Setup sets 48 kHz and shows one row per channel
  for its input mode, gain (with **bottom** and **top** buttons for the
  knob's end stops) and pad, so each channel records in volts. A capture
  warns when an optical input carries no signal or a channel looks
  unconnected. A rate below 44.1 kHz is captured at 48 kHz and
  decimated, so the iD44's clock is never switched (switching it restarts
  the iD mixer).
- **Per-channel gain and full scale for any interface.**
  `MySettings(input_gain_db=, input_mode=, input_pad=, VmaxSC=)` each take
  one value for every channel, as before, or a list with one per channel,
  and `input_pad` is new. `MySettings.input_vmax_channels()` and
  `channels_in_volts()` report the result. The clip check and the app's
  level meters judge each channel against its own full scale, and
  `dvma.launch` / `pydvma-serve --settings` now pre-fill these four
  settings in Setup.
- **Sound pressure level, A- and C-weighting, and octave bands** in the
  frequency view. A channel in Pa reads in dB re 20 µPa; a **weighting**
  selector (Z/A/C, IEC 61672-1, display only) and a **bands** selector
  (octave or one-third-octave, IEC 61260) draw band levels over the
  spectrum. The same calculations are in the new `pydvma.acoustics`
  (`weighting_db`, `band_table`, `band_levels`, `P_REF`), with a
  TypeScript twin in the app pinned to it by shared test values.
- **Calibrating from a reference tone.** The calibration dialog's **ref
  tone** button measures a recorded calibrator tone (94 dB SPL, or an
  accelerometer calibrator's level) and fills in the sensitivity, with
  warnings for clipping, a peak away from the stated frequency, or
  broadband noise. `pydvma.acoustics.reference_tone_calibration` is the
  Python side.
- **Calibrate once for later recordings.** Ticking **use for new
  recordings too** in the calibration dialog makes later recordings from
  the same device arrive calibrated, with a warning when a recording
  states a different gain or pad on that channel.
- **How each channel was calibrated is saved with the data**
  (`TimeData.channel_calibration`: spec sheet or reference tone, date,
  calibrator level and frequency, stated gain and pad, a note).

### Changed

- A stated gain may now go up to 2 dB past an interface's published gain
  range, so a unit's measured knob stop can be used (an iD44 measured
  +60.5 dB at its mic top stop against Audient's +60). Python used to
  refuse it and Setup clamped it silently. Fixed-gain interfaces are
  unchanged.
- An FFT magnitude in Pa reads `Magnitude (dB re 20 µPa)` instead of
  `Magnitude (Pa, dB)`.
- The clip warning names the channels, for example "Data may be clipped
  on input 1 (channel index 0)".
- When a sound card has fewer inputs than asked for and the channel count
  is reduced, the per-channel settings (gain, mode, pad,
  `channel_sensitivities`) are cut to match.
- A capture through `pydvma-serve` or `dvma.launch` records the sound
  card's name (`settings.device_name`) even when Setup's **Default** row
  chose it, so a calibration carried for that interface reaches it, and
  the file says which device recorded it.
- Setup's **Default** row now behaves like the row of the device it
  stands for: an iD44 as the computer's default input opens at 48 kHz
  with its per-channel gain rows, and a stated gain puts the trigger
  threshold in volts, as on the named row.
- `Recorder.stored_time_data_windowed` and `stored_freq_data` are computed
  when read, rather than kept up to date on every audio block (each was a
  full-length copy of a recording); they can no longer be assigned to.

### Fixed

- **Long recordings work through `pydvma-serve` and `dvma.launch`.** A
  recording of a few minutes (4 channels for more than about 2 minutes at
  48 kHz, or 2 channels for about 4) used to break several things at once.
  Every calculation on it (FFT, PSD, TF, sonogram) failed with "native
  engine connection closed", and so did saving it to the working folder:
  the server refused any message over 256 MB from the app and closed the
  connection, taking any other running calculation with it. The server's
  copy of the session never got the recording, and a capture bigger than
  256 MB was dropped from it silently on arrival, so a tab closed straight
  after such a recording could not get it back from the server; and on
  reopening, the app offered the server's older copy rather than the
  browser's own, newer autosave. Now the analysis connection takes
  messages up to 4 GB (the acquisition connection keeps its 256 MB limit),
  the server keeps the newest capture whatever its size and logs a warning
  if it ever has to drop an older one, and the app offers whichever copy
  of the session was saved last. Large transfers are also much faster:
  the server no longer compresses its websocket messages (a 200 MB message
  took 4.6 s to compress and stalled the live scope meanwhile; 0.1 s now),
  and the parts of a `.dvma` file bigger than 16 MB are stored
  uncompressed, so an autosave of a 5 minute, 4 channel session takes about
  1 s instead of about 15 s, during which the app froze. Such files are
  larger, about twice the size for a real recording (576 MB rather than
  282 MB for 5 minutes of 4 channels); files saved before this change
  load as they always did. The sonogram computes only the channel it
  shows, which makes it several times faster and smaller on a
  many-channel recording.
- **In Safari, the web app's results turned to garbage after loading a
  large file.** Loading the 4C6 beam data (24 sets with a 6-mode fit)
  into the browser app in Safari 27.2 gave fit lines at 10⁹ Hz and a
  ruined TF view, and **Calc TF** then failed with `ZeroDivisionError`.
  Safari's JavaScript engine has a bug: once a function has run many
  thousands of times it can treat a decimal number as if it were a whole
  number, and read only half of its bits. The in-browser engine passed
  every number of every array to Python through one such function, and
  the first large calculation was enough to set the bug off, after which
  every number the engine received was wrong (246.82 Hz arrived as
  1889785610). Arrays now go to the engine as raw bytes and the other
  settings as text, so no number goes through that function. Measured
  data was never changed, but a file saved from Safari once this had
  happened holds a corrupted modal fit (natural frequencies that are
  huge whole numbers): delete its Modal fit card and fit again, or go
  back to a copy saved before. Chrome, Edge and
  Firefox were not affected, nor was the app run through `pydvma-serve`
  or `dvma.launch`, which computes in Python on your computer. Large
  calculations also start a little faster in every browser.
- **The modal fit's lines no longer clutter the Time, Frequency and
  Sonogram legends.** The fit holds only transfer-function
  reconstructions, but every view's legend listed a "Modal fit global"
  row per channel, lines that nothing drew there (on the 4C6 beam files
  the Time legend doubled in length). Only the TF views (TF, Bode,
  Nyquist and the Fit stage) list them now.
- **The app's plot legend could cover the frequency navigator.** With
  many lines (the 4C6 beam files: 23 sets and their fit lines, about 70
  rows) in a short plot, the legend grew past the top of the plot, over
  the navigator, and hid its band fields and **zoom to band** button;
  dragged to the top instead, it hung below the plot with its last rows
  out of reach. It is now capped to the plot, its rows (or the compact
  dot grid) scroll inside it, and it is kept inside the plot when the
  window or the plot changes size. A dragged legend also stays where it
  is dropped: dropped in the lower half of the plot, it used to jump up
  by its own height on release.

## 2.8.4 — 2026-11-04

Fixes to modal fitting from the 4C6 lab: the global fit lines no longer
go wrong once the fitted modes span a wide band, **Refine** is fast
again, and the fit summary stays inside the plot with a full table of the
modal constants. Upgrade with `pip install --upgrade
"pydvma[serve,soundcard]"`.

### Fixed

- **Modal fit lines went wrong once the fitted modes spanned a wide band.**
  On the 4C6 beam data, modes fitted one by one up to about 1 kHz were
  drawn well; fitting the next one up (1370 Hz on one file, 1575 Hz on
  another) turned every global fit line 10 to 1000 times off the data,
  the earlier modes included, and **Refine** ran for minutes. The
  global constants and residues were solved on the TF divided by
  `(iω)²`, which weights low frequencies by `1/ω⁴`, and once the band
  round the modes reached down to 0 Hz the noise there, amplified by
  `1/ω²`, set every constant. They are now solved in the TF's own units,
  as the fit and **Refine** measure it, and the band runs from the lowest
  to the highest fitted mode with each end padded by 5 % of that mode's
  frequency (it was padded by a quarter of the whole span as well, which
  reached 0 Hz and modes not yet fitted). The single-mode fit itself was
  not affected. In Python this changes the results of
  `estimate_global_constants`, `reconstruct_transfer_function_global`
  (with `tf_data_list`) and `modal_refine`.
- **The app's fit summary could cover the plot and lose its minimise
  button.** With a model on many lines (20+ measurement points) it
  listed every line's `An` and `φn` under every mode, grew past the top
  of the plot and took its **▾** with it. On more than three lines it now
  keeps one row per mode, and **⊞** opens a full table of every mode's
  fn, ζ, Q, `An` and `φn` per line, with **Copy** for a spreadsheet. The
  chip never grows taller than the plot; its mode list scrolls under the
  header.
- **`calculate_fft` on a `stream_snapshot` could fail on NI hardware.**
  The live stream's time axis could be one sample longer than its data
  at some sample rates, mostly the ones NI hardware runs at instead of
  the rate you asked for (3 kHz from a 20 MHz timebase runs at 2999.85
  Hz). The FFT of a snapshot then failed with `IndexError: boolean index
  did not match indexed array`. Only Python code that calls
  `stream_snapshot` was affected; the app and `log_data` were not.
- **`signal_generator` no longer adds a sample at `t = T`** for some
  durations (8.05 s at 1 kHz made 8051 samples). It now makes
  `ceil(T * output_fs)` samples, the same as the app's generator.

## 2.8.3 — 2026-10-28

A fix for old data files: some `.npy` files from 2022 would not open in
the app. Upgrade with `pip install --upgrade "pydvma[serve,soundcard]"`.

### Fixed

- **Some old `.npy` files would not open in the app.** Files saved by
  older pydvma whose settings recorded the sample format as a numpy type
  (the 4C6 beam recordings of October 2022 among them) loaded in Python
  with `load_data`, but **Load Data** in the app failed with `TypeError:
  Object of type type is not JSON serializable`, and Python could not
  save them as `.dvma` either. They now open and save, with that setting
  kept by its name (`'int16'`).

## 2.8.2 — 2026-10-28

Fixes to the app from testing the 4C6 modal-analysis lab: renamed sets
keep their names, and a modal fit no longer loses modes when lines are
hidden. Upgrade with `pip install --upgrade "pydvma[serve,soundcard]"`.

### Fixed

- **A renamed set got its old name back.** Renaming a set in the tray
  changed only the tray card: the data kept the capture's name
  (`set_<time>`), so restoring the session, or loading the saved file,
  showed the old names again, and a notebook's `session.data` never saw
  the new ones. The rename now reaches the data at once: the set's
  `test_name`, and that of its spectra and transfer functions (also ones
  loaded from a file and not recomputed), so it is saved, restored and
  posted to the notebook session. The set's Modal fit card takes the new
  name too, where it kept the old one until the next fit.
- **A renamed channel reached `session.data` late.** It was always saved,
  but the notebook session (and the copy the server keeps for a closed
  tab) only saw it at the next change to the data. It now gets it at once.
- **A modal fit with some lines hidden lost the modes fitted before.**
  Once a model had modes, pressing **Fit** with a set or channel hidden
  (the usual way to compare a fit with one measurement) started a new
  model on the lines left showing, with no warning and no Undo. Further
  fits now add to the model over the lines it was fitted on, shown or
  not, and the Fit card says so (`all 4 lines (model)`). The lines left
  showing choose the lines for the first fit; **×** on the Modal fit
  card starts again. A fit that does start a new model over existing
  modes (another set chosen under **sets**) says so and offers **Undo**.
- **Typing a frequency band could leave the fields showing a band that
  was not the one used.** With the band at 100–140 Hz, typing 290 into
  the minimum was refused but stayed in the field, so typing 330 into the
  maximum then gave 100–330 Hz under fields reading 290–330, and **Fit**
  fitted the peak at 120 Hz. An edge typed past the other one now moves
  the band there, keeping its width (290–330 Hz here), and a number that
  cannot be used is replaced by the band's own value.

## 2.8.1 — 2026-10-26

Two fixes to saving in the app, from the 3C6 lab, and a security update
to a library bundled in the app (DOMPurify 3.4.17, which the app does not
call). Upgrade with `pip install --upgrade "pydvma[serve,soundcard]"`.

### Fixed

- **Typing a name in the Save dialog kept only the last letter.** The
  served app's save dialog selects the proposed name so that typing
  replaces it, but it selected it again after every keystroke, so each
  letter replaced the one before. It now selects the name once, when the
  dialog opens.
- **Save Figure in the header seemed to do nothing.** It only switched to
  the Export stage, where a second button saved the figure. It now saves
  the plot you are looking at, from any stage, asking for a name first:
  in the served app through the same save dialog as Save Dataset
  (working folder, **Choose location…**), elsewhere through the
  browser's prompt. It uses the Export stage's format and background
  (PNG on white unless you change them), which now stay set when you
  leave that stage. In the dialog, a name ending in `.pdf` or `.png`
  saves that format, where it used to become `name.pdf.png`, and with
  PNG and PDF both ticked one dialog saves both files, where each file
  had its own dialog.

## 2.8.0 — 2026-10-22

Saving to a working folder on disk when the app is served locally, Clean
Impulse and Resample across all sets, modal constants on the fit chip,
and a global fit line that no longer runs off the axis ends. Minor
rather than patch: there are new public names (`launch(save_dir=...)`,
`Session.save_dir`, `pydvma-serve --save-dir`, `pydvma.savefolder`), and
`modal.reconstruct_transfer_function_global` now fades its residual
terms by default (`fade_residues=False` restores the old line). Upgrade
with `pip install --upgrade "pydvma[serve,soundcard]"`.

### Added

- **Served locally, the app saves and loads in a working folder on your
  computer.** With `dvma.launch` or `pydvma-serve`, Save Dataset, the
  exports and Save Figure used to hand the browser a download, which Edge
  put in Downloads without asking. They now open a save dialog on the
  **working folder**, which starts as the notebook's folder for
  `dvma.launch` and the current folder for `pydvma-serve`. **Choose
  location…** saves one file elsewhere without moving it, an existing
  file is never replaced without asking, and Load Data opens in the same
  folder. The header's folder button moves the working folder. New:
  `launch(save_dir=...)`, `Session.save_dir`, `pydvma-serve --save-dir`,
  and `pydvma.savefolder`. Only the served app itself can use the folder:
  another web page open in the same browser is refused.

### Changed

- **Clean Impulse and Resample act on every set by default.** They used
  to act only on the highlighted set, or the first set if none was, with
  no way to tell which. The Time stage now has the same **dataset** choice
  as the other stages: **All sets** (the default) cleans or resamples
  every set with time data, and picking one set acts on that set alone.
  Clean Impulse leaves out, and names, any set whose input channel does
  not look like an impulse; a resample of several sets has one **Undo**.
- **On a narrow window, each rail chip has a ×, and the tray drawer has a
  close button.** Deleting a set meant opening the drawer and hovering
  over its card, and the drawer closed only on Esc or a click outside.
  The chip's **×** deletes the set (or clears a modal fit, with Undo),
  and a **×** on the drawer's edge closes it. On a touch screen a tray
  card's **×** now shows all the time; it needed a hover before.
- **The fit chip shows each mode's modal constant An and its phase φn**,
  as well as fn, ζ and Q: one line under the mode, or one per line when
  the fit spans several, labelled as in the legend.

### Fixed

- **A modal fit's global line ran off both ends of the axis.** The two
  residual terms that stand for modes outside the fitted band were solved
  on the band round the fitted modes and then drawn across the whole
  axis, where they grow without limit: towards 0 Hz, and upwards once an
  acceleration or velocity TF's power of iω is applied. A clean
  single-mode TF fitted with the right TF type came out about 75 dB off
  at the ends of a 0–1000 Hz axis, from residues set by a little noise.
  They now fade out over the octave beyond the band, so far from the
  modes the line is the modes alone. A TF whose band holds too few points
  to pin them down (fewer than two per unknown) gets none, and one too
  sparse even for the modal constants now widens to its nearest points,
  not its whole axis, where noise set the residues. In Python,
  `modal.reconstruct_transfer_function_global` fades them by default
  (`fade_residues=False` restores the old line). If the line far from the
  peak now sits away from the data, check the **TF type**: the residues
  used to cover for a wrong one near the peak.

## 2.7.1 — 2026-10-22

Fixes saves in the web app collecting every set deleted before them
(found in the 3C6 lab), plus smaller web-app fixes and a clearer
frequency navigator, sonogram and log axes. Upgrade with
`pip install --upgrade "pydvma[serve,soundcard]"`. A patch, though
borderline: nothing is removed and nothing needs changing to keep
working, but the CWT's automatic band in Python
(`calculate_cwt` / `calculate_damping_from_cwt` with `f_range=None`)
now starts higher on long records, and `analysis.LOG_FREQ_DECADES` is a
new public name.

### Changed

- **The frequency navigator's buttons are labelled in words.** The bare
  ‹ › ⤢ ⤡ glyphs did not say what they did; they now read **‹ peak**,
  **peak ›** and **zoom to band**, which stays lit while the strip is
  zoomed and shows the full range again when clicked.
- **Messages that offer Undo can now be closed.** A message with a button,
  such as Refine's warning that a mode moved far from its peak, or
  *Modal fit cleared*, had no close button and stayed on screen until you
  used its button or reloaded the page. It now has a **×**, which closes it and keeps the
  result. The session-restore offers keep their own **Dismiss** instead.
- **The sonogram remembers a frequency axis for each method.** Switching
  between STFT and CWT reset the frequency range and lin/log to that
  method's default every time. Each method now gets back the range and
  scale it last had; a method shown for the first time still opens on its
  default (linear for STFT, log for CWT). The time range is shared.
- **Log frequency axes open three decades below their top.** A log axis
  cannot reach 0 Hz, so it used to start at the first frequency bin, which
  on a long record is a fraction of a hertz: a 30 s capture at 3 kHz
  opened at 0.03 Hz, with most of the axis empty. The Frequency, TF,
  Sonogram and live-scope log axes now open at the top divided by 1000
  (1.5 Hz at 3 kHz, 24 Hz at 48 kHz), or at the first bin if that is
  higher; a typed lower limit still wins. The frequency navigator now
  follows a log axis too: it had stayed linear unless zoomed.
- **The CWT's automatic band stops three decades below its top**, by the
  same rule, in the web app and in Python (`calculate_cwt`,
  `calculate_damping_from_cwt` with `f_range=None`; the rule is
  `analysis.LOG_FREQ_DECADES`). It started at about 4/T, so long records
  computed many rows below 1 Hz. A 30 s capture at 3 kHz now runs from
  1.2 Hz, not 0.13 Hz, with a quarter fewer rows, and a full-resolution
  CWT of 30 s at 48 kHz needs 3.7 GB instead of 6.4 GB. A short record keeps its old band.

### Fixed

- **Deleting a set with its tray × now takes it out of the saved data.**
  The × removed the card from the tray but left the measurement in the
  session, so every later Save still wrote every set deleted before it,
  with its FFT and transfer function. Log, save, delete, log again, and
  the second file held both measurements. The same applied to exports,
  the autosave, a restored session and a notebook's `session.data`.
  In the 3C6 lab, each "one beam per file" save held the whole session,
  so the coupled-beam prediction read the wrong transfer function. Files
  already saved this way still load with every set they hold; delete the
  extra ones and save again.
- **A modal fit made with x(iω) already set drew its fit lines without
  it.** The data was plotted with the x(iω) power but the fit lines were
  not, so with a power of −1 they sat about 56 dB above a 100 Hz mode.
  The fit lines took the power only when it was changed after fitting;
  they now follow it whenever they are drawn, including after loading a
  file. The fit itself is unchanged: it uses the measured values and the
  **TF type**, so its results never depended on the display power.
- **Zooming the frequency navigator to a band left a stray blue box above
  the strip.** The box was the full-range miniature, whose track drew
  almost exactly in the card's background colour, so only the zoomed
  part showed, with nothing to say what it was. The miniature now has an
  outlined track, a faint trace of the spectrum, its end frequencies, and
  a shaded funnel joining the zoomed part to the strip below.
- **Opening an NI stream no longer prints the recorder object.** A
  leftover debug `print` in `streams.start_stream` put
  `<pydvma.streams.Recorder_NI_nidaqmx object at 0x…>` into notebook
  output (the 3C6 stepped-sine widget's, for one) each time it opened
  or rebuilt the NI task.

## 2.7.0 — 2026-10-16

Lossless data exports, transfer-function calibration in the web app,
the Vibration Apps' CSV import, and changing the open app's settings from
a notebook. Minor rather than patch: both data exports change format, so
scripts that read pydvma's CSV or `.mat` files need updating, and files
written by 2.6 and earlier cannot be read back; there are also new public
names (`import_from_vibration_apps_csv`, `set_calibration_factor(units=)`,
`Session.apply_settings`, `options.pretrig_level`), the default trigger
level is now 5 % of full scale, and Best Match in the web app now stores
its factors on the transfer functions instead of the channels.

### Changed

- **The default trigger level is 5 % of the input's full scale, in Python
  as in the web app.** `MySettings(pretrig_threshold=...)` now defaults to
  `None`, which `log_data` resolves when the capture runs: 0.25 V on a
  ±5 V NI range (it was an absolute 0.05 V), and unchanged at 0.05 on an
  uncalibrated soundcard. The new `options.pretrig_level` gives the level
  a capture will use. Before, a `dvma.launch(settings)` that never set a
  threshold also sent 0.05 to the app, overriding the app's own
  5 %-of-full-scale default. A threshold you set is used as before.
- **An *across sets* TF in the web app averages only the sets set to
  *across sets*.** It averaged every compatible set with time data, so a
  noise recording loaded beside hammer hits saved as *across sets* was
  mixed into their average by Calc TF, or by a recompute such as Clean
  Impulse. Choosing *across sets* with **Dataset** on *all* still averages
  every recording; a set on *within set* or *none* now gets its own TF
  from the same Calc TF instead of none.
- **The web app always saves each set's Frequency and TF settings,**
  defaults included (it saved only changed ones), so a reopened file
  keeps exactly the window and averaging it was saved with, and a file
  with none recorded can be told apart.
- **A settings document's `null` now clears that setting in the web
  app.** `/config` (from `dvma.launch` or `pydvma-serve --settings`)
  with `"pretrig_samples": null` disarms the trigger, and a `null`
  threshold, channel, timeout or NI field returns to the app's default; a
  key the document leaves out still leaves the app's value alone. At
  start-up the app holds its defaults, so a launch fills in Setup exactly
  as before. Number fields no longer read `null`, `""` or `true` as
  numbers.

- **CSV and MATLAB exports now hold everything a `.dvma` holds, and load
  back.** `export_to_csv` and `export_to_matlab` (and the web app's
  Export CSV / Export Matlab) write one file each: format `pydvma-csv 1`,
  a readable table per item (axis rows, `.re`/`.im` column pairs,
  coherence beside the TF) plus the `.dvma` manifest on one `#` line; and
  format `pydvma-mat 1`, `pydvma_items` (one struct per item with its
  exact arrays, `d.pydvma_items{2}.tf_data` in MATLAB) plus
  `pydvma_manifest` as JSON. `load_data` and the web app's Load Data read
  both back, giving exactly what a `.dvma` save/load gives: calibration,
  units, names, timestamps, links between sets, coherence,
  cross-spectra, sonograms, modal fits and the app's own state. Every
  measurement keeps its own axis. **Removed:** the one-file-per-kind CSV
  (every set on the first set's axis, complex values as `(re+imj)` text,
  a crash on sets of different lengths), and the `.mat`'s interpolated
  `time_data_all` / `freq_data_all` / `tf_data_all` matrices with their
  `*_cal_factors` / `*_units`. Files written that way by pydvma 2.6 and
  earlier cannot be read back, and `load_data` says so. Both functions
  take a `DataSet` or any data list. The web app's exports run the same
  Python writers in the engine, so Export CSV now starts the engine as
  Export Matlab already did, and both ask Save's sonogram question.
- **Best Match stores its factors as each transfer function's factor,
  not in the channel calibration.** Channel (sensor) calibrations are no
  longer overwritten, and the time and spectrum views no longer move. It
  now matches the reference as displayed, so the other sets land on a
  calibrated reference's level and take its unit. Previously it aimed at
  the reference's output-channel factor, which was wrong whenever the
  reference's input channel was calibrated too.
- **The web app writes a saved transfer function's unit with brackets,**
  `(m/s²)/N` as Python does, instead of `m/s²/N`.
- **A transfer-function-only dataset labels its axis with its own unit,**
  and a modal fit of some of a set's lines labels each with its transfer
  function's unit instead of the channel units.
- **The web app opens on Setup,** the first stage of a measurement,
  instead of Time. With no live input (no browser microphone support, or
  a bridge that does not answer) it opens on Time as before, and loading
  a file from Setup or Live moves to the stage that shows its data.

### Added

- **Change the open app's settings from the notebook:
  `session.apply_settings(settings, window=..., tf_averaging=...)`.**
  For a lab that moves from noise captures to the hammer without closing
  the app. Every open tab fills in Setup and the trigger as `launch` does
  at start-up and shows where the settings came from; `/config` is
  replaced too, so a tab opened or reloaded later starts from them, and
  with no tab open the call says so. The settings replace the previous
  ones whole, so `pretrig_samples=None` disarms the trigger. While a
  capture is logging, armed and waiting, or part way through a Nonlin
  run, the call raises and nothing changes. A new rate, channel count,
  device or NI range takes effect at the next capture, as after a Setup
  edit. It prints a one-line confirmation, e.g. `logger settings:
  3000 Hz, 2 ch, 6 s, trigger armed on ch 0 at 0.25 V (applied in 1 app
  tab)`. `window` (`'hann'`, `'hamming'`, or `None` for none) sets the
  Frequency and TF cards' window, and `tf_averaging` (`'within'`,
  `'across'`, `'none'`) the TF averaging, for the captures taken from then
  on and for loaded data that records no analysis settings (a file
  written from Python); data already in the app, and files saved from the
  app, keep their own.
  `dvma.launch` takes the same two keywords, and a `pydvma-serve
  --settings` file the same as `analysis_window` / `tf_averaging` keys.
  The server sends tabs a new `apply_settings` frame and each answers
  `settings_applied`; an app build without it is reported as not
  answering.
- **Import the Vibration Apps' transfer-function CSV.** The CSV that the
  3C6 **Transfer function** app saves (format `vibration-apps-tf-csv 1`)
  loads with `load_data`, which recognises it by its first line, or with
  the new `import_from_vibration_apps_csv`, and through **Load Data** in
  the web app (the same Python parser, via the engine). One `TfData` per
  measurement, on its own frequencies: H1, its coherence (None for a
  result of one frame), the measurement time, and the app's settings and
  notes in `source_settings['vibration_apps']`. The file's H2 columns are
  not imported. Any other CSV, including pydvma's own `export_to_csv`
  output, is refused with a message saying so. Format 2 (the app's "time
  data" box) brings each measurement's time series as a `TimeData`, and
  the app's auto-spectra `Gxx`/`Gyy` come in as a `CrossSpecData`; a
  measurement's items share one `id_link`, so the web app shows each as
  one set. An H1 with no phase anywhere is flagged in its name and warned
  about.
- **Calibrate a transfer function directly in the web app.** The
  Calibrate dialog gains a **Transfer function** section: a factor per
  line that multiplies the measured transfer function, with its unit as
  response over reference. Use it when the transfer function's true
  level is known but the sensors' sensitivities are not, as for a free
  mass, whose accelerance is `1/m`. It replaces the ratio of the channel
  factors in the transfer function view, the modal fit and Best Match,
  leaves the time and spectrum views on the channel calibration, and is
  saved into the stored `TfData`'s own factors and units. A factor set
  in Python with `tf_data_list.set_calibration_factor` now shows when the
  file is opened in the web app; it used to be ignored. The dialog's unit
  menus gain **m** and **m/s**.
- **`TfDataList.set_calibration_factor(..., units=...)`** sets the
  calibrated unit with the factor, as a string (`'(m/s)/N'`) or a
  `(response, reference)` pair, bracketed as `calculate_tf` writes it.

### Fixed

- **A second `dvma.launch` while one was open printed a red "opening
  handshake failed" traceback.** Its recovery scan checks whether the
  first session's port is still live, and the check connected and hung
  up without a request, which the live server logged as an error. It now
  asks for `/config` like any page request, so nothing is logged.
- **A stored cross-spectrum showed its coherence in the web app's CSD
  view.** Loading a `.dvma` (or an import) holding a `CrossSpecData`
  seeded only its coherence, so the view fell back to plotting it under
  the `|S_xy|` label, and PSD showed nothing. The loader now seeds the
  auto-powers and `enbw_hz` too, as a computed one has.
- **A joint modal fit across transfer functions on different frequency
  axes read the wrong rows of every set after the first.**
  `modal_fit_all_channels` took the in-band rows from the first set's
  axis and read the same rows of the others, so a set at another sample
  rate or frame length gave a silently wrong fn and zeta (or an
  IndexError when it was shorter); `modal_refine` and
  `reconstruct_transfer_function_global` had the same assumption. Each
  set is now fitted on its own points inside the band, with the poles
  shared and each column weighted equally whatever its resolution. When
  every set shares one axis the results are unchanged, to the bit. A set
  with no points in the band raises an error naming it, and
  `freq_range=None` now spans every set's axis. The web app's Fit stage
  no longer interpolates the sets onto the first one's axis.

### Security

- Web app dependency updates for seven Dependabot advisories, lockfile
  only: dompurify 3.4.16 (two low-severity DOM XSS advisories in its
  `IN_PLACE` mode; it ships inside the PDF-export library but the app
  never calls it), devalue 5.9.3 and source-map-js 1.2.2 (build tools
  only, not shipped).

## 2.6.0 — 2026-09-29

Follow-ups from the 2.5.0 calibration review — the questions it left
open, answered and built — and the fixes and decisions from a review
that ran every documented example. Minor rather than patch: there are
new public names (`OutputRescaledWarning`, `CrossSpecData.enbw_hz`,
`analysis.wrap_unit`, a density mode in the app), three defaults change
(no window everywhere in Python, no Qt file dialog, physical synthetic
test data), and the bridge protocol gains a `warning` frame. Nothing
that worked stops working: `parent` is deprecated, not removed.

Worth knowing when upgrading:

- **A file function called without a filename is now a `TypeError`**;
  there is no Qt file dialog. A path as the first argument works.
- **`DataSet.calculate_tf_averaged()` and
  `DataSet.calculate_cross_spectrum_matrix_set()` no longer apply a
  Hann window by default.** Pass `window='hann'` for random excitation.
- **Numbers from `create_test_impulse_data` and its siblings change**:
  the response is now the physical velocity, fitted with
  `measurement_type='vel'`.

### Added

- **A genuine power spectral density in the Frequency stage.** The
  quantity buttons are now **FFT / Power / PSD / CSD**: *Power* is the
  power spectrum in `unit²` (what the old *PSD* button actually plotted,
  correctly labelled since 2.5.0) and *PSD* is the density in
  `unit²/Hz`, obtained by dividing by the analysis window's effective
  noise bandwidth. Both come from ONE compute, so switching between them
  costs nothing. Read a discrete tone off *Power* (a sine of amplitude A
  peaks at A²/2, whatever the resolution); read a broadband noise floor
  off *PSD*, whose level does not move with Δf. A file that saved the
  old *PSD* mode reopens on *Power* — the id is deliberately not reused,
  so no saved view silently changes meaning.
- **`CrossSpecData.enbw_hz`** records the window's effective noise
  bandwidth, `fs * sum(w**2) / sum(w)**2`, so `Pxy / enbw_hz` is a
  spectral density. Computed by `calculate_cross_spectrum_matrix`,
  inherited by `calculate_cross_spectra_averaged`, round-tripped through
  `.dvma`, and returned by the engine op `calc_psd` as `enbw`.
- **A full-scale field for an uncharacterised soundcard.** Setup → full
  → levels now offers **full scale (for calibrated volts)** on an
  interface pydvma has no profile for — there is no published input
  level to derive `VmaxSC` from, so the measured volts-peak is entered
  directly. Without it such a device stays at the uncalibrated 1.0
  placeholder and captures are full-scale fractions wearing a `V` label.
  The Calibrate dialog follows suit: on such a set the sensitivity reads
  `FS / (unit)` rather than `V / (unit)`, with a note saying why.
- **`analysis.wrap_unit`** (and its JavaScript twin), which parenthesises
  a compound unit before composing it. A transfer function of an
  accelerometer over a force gauge now stores `(m/s2)/N` instead of the
  readable-two-ways `m/s2/N`; the CSV and MATLAB export headers follow.
  Idempotent, and pinned across the two languages by the shared
  `UNIT_WRAP_VECTORS`. Files written earlier keep the string they were
  written with — it cannot be split back into numerator and denominator
  without guessing.
- **`signal_generator` warns when it scales a waveform down.** A
  waveform whose peak is past the output rail is scaled so its peak sits
  on the rail, which plays it at a fraction of the requested level. That
  used to be silent (the only trace was `acquisition.MESSAGE`); it now
  raises `OutputRescaledWarning` (a `UserWarning`, also available as
  `dvma.OutputRescaledWarning` for filtering) with the percentage left
  and what to change. The bridge passes it to the app as a pinned toast
  before the capture, and the browser's own stimulus generator says the
  same when it scales down.

### Changed

- **A capture that really is in volts now says so on the axis.** `'V'`
  is the placeholder every uncalibrated channel wears, so it has always
  read as "no unit" and left the axis a plain *Amplitude*. Where the
  capture settings show the samples genuinely ARE volts — an NI AI task,
  or a soundcard whose `VmaxSC` has been characterised — the axis now
  reads *Amplitude (V)*, and the derived views follow (`V²`, `V²/Hz`,
  `V/V`). Judged from the stored settings, so a reopened file and a
  python-written one answer the same way.
- **Changing a calibration under an existing modal fit now warns.** The
  fit reads the calibrated transfer function, so its stored modal
  constants are in the units in force when it ran; re-calibrating leaves
  them quietly in the old ones. A toast names the set and says what is
  still valid (frequencies, damping and Q are scale-invariant). It warns
  rather than re-fitting, because an automatic re-fit would discard
  rejected modes and hand refinements without being asked. A Best match
  run raises one warning for the whole run, and its Undo raises none.
- **The error for the removed `dvma.Logger` / `dvma.Oscilloscope`** now
  names an install that can actually record (`pip install
  "pydvma[full]"` — `[serve]` alone has no acquisition backend) and
  links the new Running Locally page.
- **pydvma no longer opens a Qt file dialog.** It was the last Qt code
  in the package, and no extra has installed Qt since 2.0.0, so on a
  clean install leaving out `filename` gave a bare `ModuleNotFoundError`.
  `load_data`, `save_data`, `save_fig`, the three exports and
  `import_from_matlab_jwlogger` now raise a `TypeError` that names the
  function and shows a call that works. The `parent` argument stays so
  no existing call breaks: a string or path there is taken as the
  filename, and anything else is ignored with a `DeprecationWarning`
  (it goes in 3.0).
- **Every Python analysis entry point now defaults to no window.**
  `DataSet.calculate_tf_averaged`, `TimeDataList.calculate_tf_averaged`
  and `DataSet.calculate_cross_spectrum_matrix_set` defaulted to
  `'hann'`, unlike the `analysis` functions and every other wrapper, so
  `data.calculate_tf_averaged()` tapered an ensemble of hammer hits that
  `analysis.calculate_tf_averaged` left alone. All now default to
  `window=None`, which suits impacts; pass `window='hann'` for random
  excitation. The web app keeps its own Hann, 10-frame defaults.
- **The synthetic test data is now a physical impact test.**
  `create_test_impulse_data` wrote the response as
  `exp(-t/0.1)·sin(2π·100t)` from t = 0, independent of the force pulse
  (centred at 1 ms) and labelled `m/s`: a displacement shape, 1 ms ahead
  of the force, so its transfer function carried a spurious +36° and
  only fitted as `'dsp'`. The response is now the VELOCITY of the mode
  (100 Hz, 0.1 s decay time constant, modal constant 1000 /kg) driven by
  the pulse, so it starts with the tap, peaks at about 1 m/s as before,
  and fits with `measurement_type='vel'` to fn = 100 Hz, damping ratio
  0.0159 and modal constant 1000 at 0° phase. The ensemble, the
  random-excitation data, the two-time-constant and the multi-harmonic
  generators use the same model; `create_test_impulse_data_nonlinear_v2`
  is genuinely nonlinear and stays a documented free decay. Numbers
  computed from the old synthetic data will differ.
- **Importing pydvma's own `.mat` export is refused with a clear
  error.** `export_to_matlab` writes an export-only file, but
  `load_data`, `import_from_matlab_jwlogger` and the web app's Load Data
  read it back as a silently EMPTY dataset. They now raise an error
  saying only JW-logger `.mat` files can be imported; so does any other
  `.mat` without the logger's `indata` / `yspec` variables.

### Fixed

- **The web app's Export Matlab now carries the calibration, as 2.5.0
  said it did.** 2.5.0 added `time_cal_factors` / `time_units` and the
  `freq_` and `tf_` equivalents to the MATLAB export, but only Python's
  `export_to_matlab` wrote them. The app's **Export Matlab** builds its
  file through a separate engine op, which still wrote only the
  `*_axis_all` / `*_data_all` arrays, so a calibrated set exported raw
  volts with no record of how to convert them. The op now writes the
  same keys through the same `pydvma.file` helper, from the per-column
  factors and units the CSV header already uses. On the same data the
  app's `.mat` matches Python's key for key and value for value, and
  byte for byte after the header timestamp. The app and Python still
  differ where their CSV headers already do: the app builds a transfer
  function's factor and unit from its source channels, while Python
  reads the values stored on the TF. So a TF loaded from a file written
  before `wrap_unit` exports as `(m/s)/N` from the app and as the
  stored `m/s/N` from Python.
- **A filename given positionally now works.**
  `dvma.load_data('measurement.dvma')` passed the name as `parent` (the
  old Qt dialog's parent), the first positional argument of every file
  function, and failed inside the dialog code — a `TypeError`, or
  `ModuleNotFoundError` for qtpy on a clean install. `load_data`,
  `save_data`, `save_fig`, `export_to_matlab`,
  `export_to_matlab_jwlogger` and `export_to_csv` now take a string or
  path in that position as the filename. Keyword calls are unchanged.
- **`import_from_matlab_jwlogger()` with no filename** failed inside
  `scipy.io.loadmat(None)`; it now raises the same clear `TypeError` as
  the other file functions.
- **A capture-integrity notice no longer loses the capture in the app.**
  The bridge sent its notices (input dropped during a capture, USB
  zero-fill dropouts, a stalled monitor) as `error` frames, which the
  app treats as a failed request. So a capture with dropped input was
  reported as "Recording failed", its data arrived afterwards and was
  held back, and the NEXT capture then showed the previous capture's
  data. The stall notice was dropped altogether. They are now a separate
  `warning` frame: a pinned toast, with the capture delivered as normal.
- **`DataSet.save_data` could not overwrite without asking**, so a
  scripted re-save blocked on the terminal prompt. It now takes
  `overwrite_without_prompt`, passed through to `file.save_data`.
- **`best_match` failed with its default `freq_range=None`**
  (`TypeError: 'NoneType' object is not subscriptable`); it now matches
  over the reference set's whole band, as documented. Passing a
  `PlotData` as the range failed too (it read an axis `PlotData` does
  not have) and now uses the plot's visible x-range. Its docstring now
  gives the return shape — one `(n_channels, 1)` array per set — and how
  to apply the factors.
- **`modal_fit_single_channel` works again.** It raised `ValueError:
  all the input arrays must have same number of dimensions` on every
  call, because its initial guess was built with `np.concatenate` over
  scalars. Behind that sat a second fault. The seed amplitude was scaled
  for displacement whatever the `measurement_type`, so the default
  `'acc'` fit of the synthetic impulse test converged to 98.4 Hz, not
  100.0 Hz, with its phase stuck at −90°. It now uses the seed that
  `modal_fit_all_channels` uses for one channel, and on uncalibrated
  data the two give the same answer. `result.x` is still
  `[fn, zn, an, pn, rk, rm]`. The web app uses `modal_fit_all_channels`
  and was never affected.
- **`multiply_by_power_of_iw` no longer leaves NaN at 0 Hz.** For a
  negative power the DC bin was forced to infinity before raising to
  the power, which gives 0 for `power=-1` but `nan+nanj`, with a
  `RuntimeWarning`, for `-2` and below (acceleration to displacement).
  The 0 Hz bin is now 0 for every negative power, with no warning. Only
  a bin actually at 0 Hz is treated this way, where before it was
  whichever bin came first. A BLA transfer function stores only its
  excited bins, so its first excited bin used to come out NaN. The
  function still modifies its argument in place and returns it, as
  before; deep-copy first to keep the original. The web app's x(iω)^p
  display is separate and was not affected.
- **A JW-logger `.mat` written by pydvma now imports back.**
  `export_to_matlab_jwlogger` left out two variables the logger's own
  files always carry, so `import_from_matlab_jwlogger` could not read
  its output: a time-only export had no `freq`, the sample rate
  (`TypeError`), and a spectral one no `tfun`, which says spectrum (0)
  or transfer function (1) (`KeyError`). Both are now written. One
  `freq` serves the time and spectral blocks, as in the logger, so
  where a file holds both it is the time data's rate and the spectra
  are laid on that rate's frequency grid. A spectrum above half that
  rate is cut off there, with a warning. Without time data `freq` is
  the spectra's own sample rate; it used to be twice the highest
  frequency, which is not the sample rate for an odd FFT length. The
  round trip also exposed float-rounding faults in the export: the time
  block could gain a trailing zero sample or zero out the last real
  one, a spectrum could lose its top bin to the padding value, and a
  rate could come back 1 Hz low. All are fixed; data, axes and rates
  now round-trip over 1,840 rate, length and content combinations. A
  file without `freq`, or a spectral one without `npts` or `tfun`, now
  fails to import with an error naming the missing variable. Files
  written by pydvma 2.5.0 and earlier can lack `freq` or `tfun`:
  export them again, or add the variable in MATLAB.
- **A JW-logger export now opens at the right scale in the logger.**
  `export_to_matlab_jwlogger` stored the capture's duration in `tsmax`,
  but the logger reads `tsmax` as its time plot's y-limit (it plots
  over ±`tsmax`) and saves the largest absolute sample there. A 3 s
  capture of 10 mV signals opened on a ±3 axis. `tsmax` is now the
  largest absolute value in `indata`. pydvma's import does not read it.
- **The MATLAB export no longer adds a row of zeros, or zeroes the last
  value, at some sizes.** `export_to_matlab` and the app's **Export
  Matlab** put each kind's measurements on one common axis, and float
  rounding in how that axis was built made it one step too long at some
  sizes, and at others ended it a hair past the data, so the zero
  padding replaced the last real value. A 1023-sample capture at
  1000 Hz exported 1024 rows ending in zeros, and a 1000-sample capture
  at 8533 Hz exported its last sample as 0. FFTs and transfer functions
  gained a zero top bin, or lost their top bin to 0, the same way; this
  included the ordinary case of a TF of 2048 samples at 1000 Hz averaged
  over 4 frames. The row count of an affected export changes: a single
  measurement now exports exactly its own samples and bins. Where one
  kind's measurements differ in rate or spacing, the axis can also end
  one row sooner than before; that row lay past the end of every
  measurement and held only zeros. The app and Python build the axis
  with the same code, so their files still match byte for byte after
  the header timestamp. `export_to_matlab_jwlogger` had the same faults
  and was fixed above.

### Documentation

- **Getting Started rewritten.** One Quick Start with four routes
  (browser app, `dvma.launch` from a notebook, `pydvma-serve`, plain
  Python) replaces the three overlapping quick starts on the home page,
  the installation page and the old quick start. Installation is now
  install-only, and *Basic Usage* became *Python Basics*: the data
  model, settings and saving, without the analysis examples that
  duplicated the Data Analysis guide.
- **New *Running Locally* page** is the one place for `pydvma-serve`,
  `dvma.launch`, the `Session` handle, `--settings`, the session journal
  and the native engine — previously spread across the Web Logger
  overview, *From the Qt logger* and the examples.
- **Accuracy fixes:** `load_data`/`save_data` examples now pass
  `filename=` (a positional filename failed then; it works now); settings are passed
  to `MySettings(...)` rather than assigned afterwards (assignment leaves
  derived values such as `output_fs` stale); the browser app has no
  drag-and-drop loading, so the docs no longer promise it; and the
  template notebook, which still called the removed `Oscilloscope` and
  `Logger`, now uses `dvma.launch`.
- **Removed the `polyfill.io` script** from the docs site. That domain
  was taken over in 2024 and has served malicious code; MathJax 3 does
  not need it.
- **Every page reviewed for accuracy, duplication and clarity.** Each
  topic now has one home, with links from elsewhere. Release history,
  bug stories and internal names are gone from user pages. Every Python
  example in the guides was executed; the ones that crashed or quietly
  gave wrong answers are fixed. That covered settings assigned after
  construction, pretrigger lengths over `chunk_size`, `|Y|²` sold as a
  PSD, single-frame coherence, Blackman described as sharper than Hann,
  Hann on impact records, `multiply_by_power_of_iw` accumulating
  in place, and the `best_match` scaling line.
- **Web-logger pages corrected against the app:**
  - The browser does have output and pretrigger with a threshold field.
  - Commanded drive in Nonlin is disabled everywhere.
  - Live view-time presets reach 10 s.
  - Refine needs two modes.
  - Clean Impulse only touches the force channel.
  - The app's IEPE switch applies to every channel; this is now a
    warning.
  - The app's `.mat` export carries no calibration keys.
  - The `--settings` pre-fill ignores gain, full scale and
    sensitivities.
  - New *Working with Plots* page.
- **API reference:**
  - Private members no longer publish (49 of them did).
  - Constructor signatures merge into their classes.
  - Missing public functions are listed (CWT, damping by band,
    resampling, devices, test data).
  - Docstrings written or converted to Google style throughout.
    `log_data` now renders its parameter table.
  - Broken `#anchor` links fail the strict build.
- **Housekeeping:**
  - The docs-about-docs files and `logger.yml` are deleted.
  - Contributing gains a repository map, real test commands and
    zsh-safe release steps.
  - The licence page includes `LICENSE` itself.
  - The citation no longer hard-codes a version.

## 2.5.0 — 2026-09-18

An end-to-end review of the calibration chain, from the ADC to save and
export. The architecture came out sound — captures are stored in volts,
calibration is a non-destructive display multiplier, and everything
defaults to 1 — but nine gaps sat on top of it, and three of them could
put a wrong number in front of you with no warning. Minor rather than
patch because the CSV export gains a header line, the MATLAB export
gains keys, and calibrated cross-spectra and modal constants now come
out in different (correct) units.

### Fixed

- **The cross-spectrum view applied no calibration at all.** It plots
  the cross-spectrum magnitude `|S_xy| = sqrt(Cxy · Pxx_i · Pxx_j)`,
  which carries `unit_i · unit_j`, but its display seam still assumed
  the view showed dimensionless coherence — so a calibrated pair was
  drawn in volts while every other view was in engineering units. It is
  now scaled by `cal[i] · cal[j]`, and the axis carries the pair unit.
  **Coherence itself remains calibration-invariant**, by design and now
  by test: it is a normalised ratio, so neither the bare-coherence
  fallback (no auto-power available) nor the TF view's coherence overlay
  takes any factor.
- **The frequency view labelled its PSD `unit²/Hz` when it is a power
  spectrum in `unit²`.** `calculate_cross_spectrum_matrix` normalises by
  `1/(Σw)²` — scipy's `scaling='spectrum'`, the mean-square amplitude in
  each bin — so the label overstated a noise floor by the window's
  noise-equivalent bandwidth, and the number moved whenever the
  resolution changed. The axis now reads **"Power spectrum (unit²)"**;
  the mode button keeps the familiar PSD name and states the distinction
  on hover. The **Live scope's** PSD is a genuine density in `unit²/Hz`
  and is unchanged — they are two different quantities that share a
  three-letter name.
- **Best match silently replaced a transducer calibration.** It stores
  its relative scaling factors in `channel_cal_factors`, the same slot
  the Calibrate dialog fills, and left the engineering `units` alone —
  so a channel calibrated to m/s² kept saying m/s² over numbers that had
  become relative. It now asks first, naming the measurements whose
  calibration would be replaced, and the result toast carries an
  **Undo** restoring the previous factors and units.
- **The modal fit ran on the raw transfer function.** Natural
  frequencies, damping ratios and Q are scale-invariant, so those were
  always right, but the modal CONSTANTS came back in V/V while the plot
  was in engineering units — and that is what `ModalData` persisted. The
  fit now sees the same `cal[out]/cal[in]` ratio the measured line does.
  This also closes a display mismatch: the fit's reconstruction returns
  in whatever units the fit consumed and the fit pseudo-set carries no
  calibration of its own, so a raw fit drew its recon at the raw level
  over a calibrated curve.
- **`export_to_matlab` dropped a channel from a capture that used
  `use_output_as_ch0`.** That option PREPENDS the drive column to
  `time_data` without bumping `settings.channels`, and both MATLAB
  exporters iterated the setting — so a three-column capture exported
  two and lost the last measured channel, with no message. Both now use
  the array's own shape. (`export_to_csv` was never affected.)
- **`calculate_cross_spectra_averaged` returned a mismatched pair** on
  the same captures, sizing `Cxy` from the stale channel count while
  `Pxy` came from the data: `Pxy` (3, 3, F) alongside `Cxy` (2, 2, F).
- **`CrossSpecData` did not default its calibration to all-ones**, the
  one data class that kept a `None` where `TimeData`, `FreqData` and
  `TfData` all fall back to the identity.
- **The coerced NI input voltage range was never read back.** DAQmx
  honours `min_val`/`max_val` only up to the discrete ranges a device
  actually has, rounding UP to the nearest one that contains the request
  — a 9234 is fixed at ±5 V and accepts any `VmaxNI` silently, a 6212
  asked for ±1 V runs at ±2 V. The sample rate has been read back and
  adopted for exactly this reason since 2.4.2; the range had no
  equivalent, so `settings.VmaxNI` could name a rail the hardware was
  not using, and both the capture clip warning (at 0.95·VmaxNI) and the
  live level meters judged against it. The real range is now adopted
  from the task, and the stream-reuse check covers a coerced range as
  well as a coerced rate, so re-requesting the original value still
  reuses the running task instead of repeating the ~2 s IEPE warm-up.
  (The error was always in the safe direction — a false "may be
  clipped", never a missed one — since coercion only ever goes upward.)

### Changed

- **The CSV and MATLAB data exports now carry the calibration as
  metadata.** Both still write the stored arrays RAW, in volts, with no
  calibration applied — that is deliberate, and it is why the numbers
  differ from the ones on screen — but the file now says so instead of
  leaving the discrepancy silent:

    - the CSV opens with a `#`-commented header naming the per-column
      `cal_factors` and `units`. It is written through
      `np.savetxt(header=...)`, so the numeric rows are byte-for-byte
      what they always were and `np.loadtxt`, `np.genfromtxt` and
      `pandas.read_csv(..., comment='#')` skip it by default;
    - the MATLAB file gains `time_cal_factors` / `time_units` and the
      `freq_` and `tf_` equivalents alongside the arrays it has always
      written. Purely additive — existing scripts are unaffected.

    The browser writes byte-identical CSVs: `pydvma.file.format_cal_factor`
    and its JavaScript twin are pinned to each other by shared
    known-answer vectors, as the `.dvma` signature already is.

- `pydvma.file` gains `format_cal_factor` and `CAL_FACTOR_FORMAT_VECTORS`
  as public names, for anyone reproducing the header format.

## 2.4.4 — 2026-09-14

The 3C6 lab rounds on 2.4.3, plus the two lab-feedback items that came
back with them. The 2i2 coherence hunt closed with no software fault:
the lab PCs could not keep up with a long high-rate USB stream, and the
same rig on a Mac, in shorter captures, and through a USB NI card all
gave good data. What did need fixing was an NI impulse test that never
said "triggered", an across-sets TF average that refused a mixed
ensemble and left coherence reading 1, a half-frozen live scope, level
meters that called a healthy NI capture clipped, and a frequency
navigator you could scope but not un-scope.

### Fixed

- **NI impulse tests said "waiting for trigger" while recording, and
  reported a timeout or a trigger at random.** The NI recorder raised
  its trigger flag only once the window was complete, so the bridge's
  poller saw nothing until the end and then raced `log_data`'s reset.
  `Recorder_NI_nidaqmx` is now two-phase like the soundcard recorder:
  `trigger_detected` at the crossing, `capture_complete` when the
  window is in (exactly where the old flag was raised, so the
  hardware-verified slicing is unchanged). The app reports "triggered"
  within a poll tick of the tap (3C6 lab, PCI-6220, 2026-09-10).
- **Across-sets TF averaging died on a mixed ensemble and showed
  coherence 1.** `calculate_tf_averaged` averaged cross-spectra bin by
  bin with no compatibility check; an ensemble mixing channel counts,
  lengths or a DAQ's two coercions of one nominal rate (3000.3 vs
  2999.88 Hz) raised on a shape mismatch, and the app's ensemble
  included every time-bearing set, so a single-channel set refused the
  whole compute and the stale per-set single-frame lines (coherence
  ≡ 1) stayed on screen. Records are now truncated to the shortest,
  channel count and sample rate (to 0.1 %, `TF_ENSEMBLE_FS_TOLERANCE`)
  must agree and are refused by name, `n_samples` is stamped into the
  provenance, and the web logger's ensemble is the compatible sets with
  the others named in a note after the average is drawn.
- **A zeroed DC bin flattened the whole TF under an x(iω) power.** The
  dB transform floors `log10(0)` at a finite −300 dB, which autoscale
  followed; magnitude and PSD lines now flag their dB floor
  (`DB_FLOOR`, `dbY`) and autoscale ignores it. The data is unchanged.
- **Setup showed Web Audio controls for a bridge driver.** The "device"
  section of Setup-full (mic capabilities, "allow mic access",
  echo/noise/AGC switches, latency hint) is getUserMedia machinery and
  is now rendered only off the bridge; the capture-rate row labels its
  two selects "strategy" and "hardware rate" and omits the latter when
  the device publishes no rate ladder (an NI device), where it showed a
  lone "auto".
- **The live level meters read an NI capture as permanently clipped.**
  The web logger judged peak levels against a hard-coded 1.0, which is
  right for a normalised soundcard stream and wrong for an NI AI task,
  whose samples are VOLTS over the configured `±VmaxNI` range: a healthy
  3 V reading on a ±5 V rail pegged every bar and latched CLIP (3C6 lab,
  USB NI card, 2026-09). The bridge now reports the stream's full-scale
  reference with every configure (`serve._input_scale_fields` →
  `inputVmax` / `inputVmaxIsVolts`, straight from `MySettings.input_vmax`,
  the same rail `acquisition.log_data` checks its capture-time clip
  warning against), and the meters, the latching clip flag and Setup's
  level check all divide by it. A bridge that does not report one keeps
  the 1.0 assumption, so Web Audio and an uncalibrated jack are
  unchanged. Bar tooltips now also give the reading in volts wherever
  the rail has a voltage meaning.

### Changed

- **The frequency navigator's scope button is a toggle.** Scoping the
  strip to a band was one click; the only way back out was a
  double-click on the thin context ribbon, which nobody finds. The ⤢
  head button now becomes a lit ⤡ once scoped, and clicking it clears
  the scope and re-expands the strip to the full bandwidth. The ribbon
  double-click still works.
- **Clean Impulse is offered only where the input channel looks like an
  impulse** — at most 25 % of its energy in the second half of the
  record (`lib/analysis/impulse.ts`); otherwise the Time card says why.
  A set already cleaned keeps its button so the toggle can come off.
- The TF card's window list starts with 'none', like its averaging
  list.

- **Live scope showed a frozen right half while the left half
  scrolled.** The web logger's monitor estimated how many new samples
  to ship each tick from elapsed wall-clock time, and re-shipped the
  newest stretch whenever the device delivered late or in bursts —
  measured on a Scarlett 2i2 (3C6 lab, 2026-09-10): 11 % of all
  shipped samples were duplicates even while the device streamed at
  the right average rate, and a stalled USB link froze the newest part
  of the display outright. The hardware recorders now count the frames
  they write into the scope ring (`osc_samples_seen`), the bridge ships
  exactly that many (`serve._osc_snapshot` reads count and window
  consistently), and a device that delivers nothing for
  `serve.MONITOR_STALL_S` (2 s) pins a "stream has stalled" toast
  instead of leaving a silent, half-frozen scope. Verified live: zero
  re-shipped samples across 170 consecutive frames on the same 2i2.
  The mock recorder keeps the wall-clock scheme (its window is static).
- **A Windows audio endpoint that opens but never delivers is reset
  automatically.** Seen three times on Scarlett 2i2 4th Gen
  interfaces: after some stream churn every new stream on the device
  starts normally and delivers nothing, on every host API, for
  minutes, and an exclusive-mode open of the device's WASAPI endpoint
  restores delivery. `Recorder.init_stream` now waits one second
  (`streams.FIRST_SAMPLES_GRACE_S`) for the first callback and on
  silence performs that exclusive cycle on the WASAPI twin and reopens
  the stream, reporting the outcome (`wedge_note`, also in the web
  logger's configure reply). A healthy open is not delayed.

### Investigated (no code change)

- **The 2i2 coherence collapse was the lab PCs, not pydvma — closed.**
  The same interface and rig gave good data on a Mac, in shorter
  captures on the lab PC, and through a USB NI card on the lab PC.
  Nothing in the acquisition chain is at fault. What reproduces it is
  host load: with commit charge at 90 % of its limit and 4.5 % disk
  free, four processes churning 100 MB arrays produced 12–480
  zero-filled packet gaps in 30 s captures and lifted the accelerometer
  channel's noise floor 10–25 dB, three times out of three, while disk
  load and playback through the 2i2 did not. A buffering A/B then
  showed the loss sits below any user-space buffer: PortAudio block
  sizes from 100 to 9600 frames and host buffers from 22 ms to 1.2 s
  all lost 1.2–2.0 s of every 30 s, PortAudio's overflow counter at
  zero throughout. The USB NI path on the same PC shows the same
  ceiling from the other side — decimation at a high sample rate over
  a long capture occasionally drops samples (missing data, not low
  coherence). Practical envelope: a machine with memory and disk
  headroom, or shorter captures. Notes in
  `dev/hardware-lessons-learnt.md` and
  `dev/2026-09-04-round14-2i2-lab-coherence.md`; harness in
  `dev/soundcard_load_check.py`.

## 2.4.3 — 2026-09-04

Same-day follow-up to 2.4.2 from the 3C6 lab and the office bench: a
two-channel NI stimulus bug that shipped in 2.4.2, the "Default"
device recording mock sines, silent USB dropouts now reported, and the
intermittent single-channel TF error.


### Fixed

- **Two-channel NI stimulus at a coerced rate failed to write.** The
  2.4.2 AO resample handed DAQmx a transposed view that is not
  C-contiguous, which nidaqmx refuses (`array must have flags
  ['C_CONTIGUOUS']`); the waveform is now copied into C order. Shipped
  in 2.4.2; caught on the office bench the same day.
- **Intermittent "Transfer function needs at least one output channel —
  set “set” has only one channel"** with two-channel sets present.
  Compute over all sets fed TF-only sets (a loaded transfer function,
  or a Nonlin/BLA result) to the single-channel guard; FFT, PSD and TF
  over "all" now consider only time-bearing sets, and an explicit
  TF-only target is refused with a clear message.
- **"Default" input recorded mock sines.** `dvma.launch()` with no
  settings (and `pydvma-serve` with no `--driver`) started the bridge
  with `device_driver='mock'`, while the capability handshake labelled
  the app's Default row with the operating system's default input —
  the Scarlett on the bench. Pressing Log without picking a device
  therefore logged 100/200 Hz mock sines under a Focusrite label (3C6
  lab, 2026-09-04). The default driver is now `'auto'`: a configure that
  names no device records from the OS default input soundcard, moved
  onto the recommended backend of that interface (WASAPI/WDM-KS rather
  than the 16-bit, silently-resampling MME twin), and falls back to
  the mock generator only when there is no soundcard. The reply and
  the launch banner say which device "Default" resolved to.
  `--driver mock/soundcard/nidaq` keep their old meaning.

- **Silent dropouts are now reported.** A USB audio driver that loses a
  packet zero-fills it and PortAudio never raises an overflow, so a
  capture could carry stretches of exact digital silence (measured on
  a Scarlett 2i2 4th Gen: 8 samples to 188 ms, both channels at once)
  with the capture-integrity toast silent. `log_data` now scans every
  capture for all-channel exact-zero runs
  (`acquisition.exact_zero_dropouts`, `DROPOUT_MIN_RUN`), parks
  `(count, seconds)` in `acquisition.LAST_CAPTURE_DROPOUTS`, prints a
  warning naming the USB link, and the web logger pins the same toast.
  Leading zeros and effectively silent records are not counted.

### Added

- `dev/channel_noise_check.py`: per-capture report of which channel's
  own noise floor jumps, per-second coherence, inter-channel lag and
  exact-zero dropouts for any `.dvma` — the round-14 diagnostic that
  separates "the acquisition dropped data" from "one input is noisy".
  Its common-cause verdict is calibrated on the lab files (lag-0 peak
  ratio > 1.5) and says "not applicable" when the channels share
  signal above 6 kHz.
- `dev/twoi2_known_source_check.py`: known-source test of a 2-in
  soundcard from the bench cDAQ (identical / ratio / delay stimuli,
  any Windows host API, raw sounddevice and `log_data`), and
  `dev/twoi2_loopback_check.py`: the round-14 loopback discriminator
  (analogue inputs vs the 2i2's digital loopback pair in one stream).

### Investigated (no code change)

- **2i2 coherence collapse on the 3C6 rig (round 14,
  `dev/2026-09-04-round14-2i2-lab-coherence.md`).** Not an acquisition
  fault: zero input overflows in every capture, and the same
  intermittent noise appears in raw `sounddevice` captures that never
  touch pydvma. Traced by the evening to frame-level corruption of
  BOTH channels in the 2i2's digital path (device, USB link or power):
  simultaneous one-sample outliers on both channels, a high-frequency
  floor 10–20 dB above a clean capture on both, envelope correlation
  0.63 at lag zero above 6 kHz against 0.19 when clean — visible only
  on the accelerometer because that signal is the weaker one. Cables,
  extensions, charge amp and accelerometer were exonerated by Tore's
  own swap and NI runs.

## 2.4.2 — 2026-09-04

Fixes for the 2026-09-04 cDAQ lab round on 2.4.1 (round 13,
`dev/2026-09-04-round13-cdaq-lab-feedback.md`): long NI captures
came back with silent stretches and leading zeros, coherence collapsed
into a lobed comb, and every stimulus stopped early. Root-caused and
re-verified live on a cDAQ-9174.

### Fixed

- **NI captures lost samples on long or high-rate captures.** The NI
  recorder still shifted its whole capture buffer per chunk (the
  O(buffer) design 2.4.1 replaced on the soundcard side): at
  12.8 kHz × 60 s × 5 ch that is a 30 MB memmove per 7.8 ms chunk,
  and once the host fell behind, DAQmx kept the task running while
  overwriting unread samples — so the returned record was a
  time-compressed patchwork (leading zeros, the pre-/post-stimulus
  quiet spliced into the window, a sweep at twice its rate). Both NI
  buffers are now circular rings with O(chunk) writes; the DAQmx
  input buffer asks for 10 s of headroom.
- **NI overflows are now reported.** DAQmx `-200279` reads are
  counted per capture like PortAudio's overflow flag, so a lossy NI
  capture prints a warning and pins the web app's "capture integrity"
  toast instead of failing silently.
- **Stimulus played at the wrong rate on a coerced AO clock.** A DSA
  AO module (NI 9260) coerces `output_fs` onto its ladder just as the
  AI side does; the waveform generated at the requested rate then
  played fast and stopped early (8000 → 8533 Hz: 6.7 % fast, 2 s short
  on a 30 s sweep). The stimulus is now resampled onto the rate the AO
  really runs, preserving its frequencies and duration.
- **NI stream reuse compared a settings object with itself** after an
  in-place `stored_time` change (the serve/notebook pattern); the
  reuse key is now the signature frozen at task build, as on the
  soundcard side.
- **Saved sets lost their acquisition settings.** A bridged capture's
  full `MySettings` (device, IEPE, terminal config, rails, output and
  trigger fields) now travels into the set the app keeps and saves,
  and materialised FFT/TF items are stamped with their source set's
  settings, as python's own analysis functions do.

### Changed

- **Setup duration is typed or picked** (a text field plus an
  arrow-only preset list), so any length — a 40 s prefill included —
  can be entered and edited.
- **Output duration defaults to "match capture"**, an explicit switch;
  untick it to play a different length.
- The unit "FS" is spelled out as **full scale** wherever it appeared,
  to stop it reading as a multiple of *fs*.

## 2.4.1 — 2026-08-20

Same-day fixes for the first 2.4.0 lab round, which found soundcard
capture (a Scarlett 2i2) unusable: TF coherence collapsed on longer
captures and every capture began with a run of zeros. Both were
capture-integrity bugs in the soundcard recorder, root-caused live
against a signal generator; NI acquisition was never affected.

### Fixed

- **Soundcard coherence collapse.** The audio callback shifted the
  whole capture buffer per chunk — O(buffer) work against a
  milliseconds callback budget — so PortAudio silently dropped input
  on long or high-rate captures, and every drop time-warped the data
  (transfer-function magnitude survives that; coherence does not).
  Both capture buffers are now circular rings with O(chunk) writes,
  and streams open with deep host buffering (`latency='high'`), so
  callback cost no longer depends on capture length and background
  load no longer causes drops.
- **Dropped input is now reported, never silent.** PortAudio's
  overflow flag is counted per capture; a lossy capture prints a
  warning in Python and pins a "capture integrity" toast in the web
  app. Gap-riddled data that looks fine is exactly what an operator
  must not miss.
- **Captures started with zeros.** Every log rebuilt the soundcard
  stream and snapshotted before the host had delivered a full window
  (startup latency, plus WDM-KS's burst of zero-filled priming
  chunks). The stream is now reused across matching captures, the
  capture waits until the buffer genuinely holds `stored_time * fs`
  delivered samples, and leading all-zero priming chunks are skipped
  (bounded, so a genuinely silent digital input still records).
- **3 kHz on Windows/WDM-KS.** WDM-KS refuses a sub-native sample
  rate with "Sample format not supported" (-9994) rather than the
  expected invalid-rate code; the serve bridge now recognises it and
  steps the live monitor up to a runnable rate (captures were already
  delivered by capture-high-and-decimate).
- **Sample-rate dropdown.** The typed fs field's suggestion list was
  a browser `datalist`, which Chromium prefix-filters by the typed
  text — the ladder collapsed to one entry shown twice. The field now
  pairs the typed input with a proper dropdown that always lists
  every rate.
- **TF-view channel labels.** Data-tray cards now label rows the way
  the TF view draws them — `ch_1/ch_0` for the line and `ch_0 (ref)`
  for the reference channel — instead of implying two independent
  lines.
- **Session journal on Windows.** The crash-recovery spill could be
  left stale when an antivirus/indexer scan transiently held the file
  during the atomic replace; the replace now retries over a short
  ladder and any spill that still fails is counted observably.

## 2.4.0 — 2026-08-19

Three arcs in one release. The first 3c6 lab round's fixes (round 11):
every bug found in the field, plus the acquisition UX it showed was
missing. The native compute engine grown to own the whole session:
served locally, analysis runs in full CPython, `pydvma-serve` keeps
the session document (close the tab and lose nothing), and
`dvma.launch(settings)` is the notebook front door that replaces the
removed `dvma.Logger`. And the derived-data save: Save Dataset now
writes your processing — FFTs, TFs, optionally sonograms — into the
`.dvma` beside the data, signature-checked so a broken compute chain
is flagged, with per-measurement subset saving in the app and in
Python.

### Fixed

- **A bridge capture now carries the server's `unique_id`.** The webui's
  capture path dropped it, so `pydvma-serve`'s journal could never prove
  a posted document contained that capture: reopening restored the
  document *and* re-appended the capture beside its own copy. The
  session-journal e2e was checking only that a card was visible, so it
  passed with two — it now asserts the set count.
- **The journal's size guard is no longer silent.** An over-size session
  fell back to local-only autosave with a `console.warn`, so every
  server-side feature (tab-close restore, crash recovery, `session.data`)
  quietly stopped tracking the session while the app looked healthy. It
  now raises a one-shot toast saying exactly that.
- **`onsave` no longer receives a `MouseEvent` as its subset pick.** The
  header and Export-card buttons call `onsave()` explicitly; a bare
  `onclick={onsave}` would have handed the click event to the new
  optional `setIds` parameter.
- **Soundcard stimulus output no longer plays on the wrong device — or
  silences the capture.** Two stacked defects on the bridge/Python
  soundcard path: an unset output device resolved to the SYSTEM
  DEFAULT output (laptop speakers) instead of the interface being
  measured, and explicitly routing the output to the capture device
  opened a second CoreAudio stream that killed the running input
  stream — the capture came back all-zero (measured on raw
  sounddevice: macOS stops the input callback permanently the moment
  the second stream opens). Now an unset output follows the capture
  device whenever it can play (a microphone-only input still falls
  back to the default output), and a same-device capture+stimulus runs
  as ONE full-duplex stream — the capture stream plays the stimulus
  itself. A bridge **cancel now also stops a soundcard stimulus
  mid-play** (the playback wait polls the cancel event; previously it
  was uninterruptible). Live-verified on a Scarlett 2i2 4th Gen:
  direct path, /ws bridge path incl. mid-stimulus cancel, and the BLA
  loopback identity harness (G ≡ 1 to 4e-17 through the duplex
  stream).
- **The soundcard trigger now actually triggers.** Three stacked
  defects fixed: Setup's trigger fields never armed anything (and the
  group only rendered when NI was installed); the threshold compared
  volts against a full-scale-era default — 0.05 V is noise on a
  13.8 V-full-scale 2i2, so armed captures fired instantly; and
  `trigger_detected` in the soundcard recorder really meant "capture
  finished", so detection lagged by the whole record and timeouts
  silently fell through to free-run. Triggering is now two-phase
  (detection at the crossing, sample-exact pretrigger alignment), the
  threshold field knows its units (volts with a live % FS hint on a
  calibrated interface) and defaults to 5 % of full scale, and the
  timeout bounds only the wait.
- **Cancel works mid-log** on the bridge: the server answers control
  messages during a capture, the capture polls a cancel event
  everywhere it waits (stimulus stopped cleanly), and the client
  unwinds without touching the dataset.
- **CWT damping no longer dies on lab-length records.** The transform
  pre-flights its allocation against a 768 MiB ceiling and refuses
  with the numbers and remedies instead of numpy's bare "array is too
  big"; the fitted band's top now sets a time decimation; the band
  boxes reach the fit; the default band's low end tracks the wavelet
  Q; CWT sonograms default to the log frequency axis their native
  grid needs.
- **fs can no longer be invisible.** An off-ladder sample rate
  rendered the Setup dropdown blank while staying in force — the root
  cause of both "couldn't set fs anywhere" and a transfer function
  whose axis read 0–5000 where 0–500 was expected. The control is now
  a typed combo (accepts `3000`, `3k`, `48 kHz`) with the device
  ladder as suggestions, and it always shows the value in force.
- **The live scope stays truthful**: after a decimating log the stream
  is restored to the configured rate (it used to stay at the capture
  rate, scaling the scope's axis by up to 12×), and the configure
  reply reports the genuinely delivered rate.
- **Axes re-fit when they should.** Auto X/Y now *restore automatic
  fitting* instead of freezing the current extent; new data landing in
  a view re-fits y (and x if the view was empty); unit-changing view
  switches drop the stale range; an automatic y fits what is inside
  the current x window; an x-only zoom no longer silently pins y.
- **A Python round trip no longer strips app-authored `.dvma` state.**
  The web app stores per-item document state the Python reader does not
  interpret (channel labels, per-set analysis settings, a modal fit's
  measurement type and source mapping). `container.load` used to drop
  those manifest keys and `save` never wrote them back, so opening and
  re-saving a file in Python quietly discarded them — and, with the new
  session journal, so did every `session.push`, permanently, because the
  app reloads and autosaves the stripped document. Unknown per-item keys
  now survive verbatim; the reader's own fields still win on collision.

### Added

- **Acquisition progress**: a determinate bar against the capture
  duration, a capture-relative clock that holds while armed, and an
  unmissable "armed — waiting for trigger" state.
- **Long-calculation progress + Stop**: CWT computations report
  determinate progress from inside the engine; past ~3 s the Sono card
  shows a bar with a **Stop** that terminates and reboots the engine
  (the only reliable interrupt on the WASM worker).
- **Trigger essentials in Setup basic** (arm, threshold, channel),
  capability-gated per device; advanced fields under Full, which is
  now organised into titled sections instead of one wrapping row.
- **Sub-native rate targets** (500 Hz–5 kHz, including 3c6's 3 kHz) in
  the soundcard ladder — delivered by native capture + decimation,
  which the U24 XL's 8 kHz-floor ladder previously made unreachable.
- **The Default device names itself** — `Default — ESI U24 XL` — via a
  new `default_input` capability.
- **Nonlin stage redesign**: Δf and period are linked inputs with
  visible units, total experiment time is the card's headline, an
  M × n_exc progress grid with ETA runs during capture, re-runs ask
  replace-or-keep (replace undoes; kept runs get `#2` suffixes), BLA
  result channels read `resp ch N`, and the σ overlay finally has a
  key and a one-line explanation.
- **Native compute engine.** When the app is served by `pydvma-serve`,
  analysis ops now run in ordinary CPython on the serving machine (a
  new `/engine` websocket + `pydvma.engine_host`: per-connection worker
  subprocess, binary frame protocol) instead of the in-browser pyodide
  engine — no wasm32 2 GB address-space ceiling (the CWT image budget
  rises from 0.75 GiB to 8 GiB on 64-bit hosts), full-speed BLAS,
  engine-ready in about a second instead of a pyodide boot, and Stop
  terminates just the worker subprocess (measured: the in-flight calc
  settles in under a millisecond client-side and the compute child is
  dead within tens of milliseconds). The Pages app is unchanged: the
  browser engine remains the zero-install path and the automatic
  fallback whenever the native host is absent, version-mismatched, or
  unreachable (a toast reports the fallback when serve was detected).
  Force a host with `?enginehost=` (`native`, `pyodide`, or an explicit
  `ws://` URL). The BusyChip tooltip names the active engine.
- **Session journal — `pydvma-serve` owns the session.** Served locally,
  the authoritative session document now lives in the serve process, not
  only in the browser: the app's existing debounced autosave also posts
  to the server, and every capture is registered server-side the moment
  it is taken (so a tab closing inside the two-second autosave window
  still loses nothing). A registered capture is held until a posted
  document is shown to contain it — matched by `unique_id` — so one
  taken while the app was already serialising its document, or one
  belonging to another tab, is never dropped by that post. A session
  too large to cross the `/engine` socket in one frame (192 MiB guard,
  under serve's 256 MiB cap) falls back to browser-local autosave rather
  than repeatedly severing the connection, and **says so once** — a
  toast explaining that the server-side copy is stale from here while
  the local autosave is still current (a limit that stops being
  theoretical as soon as sonograms are included on Save).
  Closing the tab therefore costs nothing —
  reopening offers *"Restore session from pydvma-serve?"*. If the serve
  process itself died, the next start finds the session file it left
  behind and the app offers *"Recover session from a previous
  pydvma-serve run?"*, with **Dismiss** deleting the file; it lives in
  the system temp dir unless `pydvma-serve --session-dir DIR` says
  otherwise. Both are offers, never an automatic load. The browser-side
  IndexedDB autosave is unchanged and the Pages app is untouched; when
  both hold a session, the server's copy is the one offered. Restoring
  brings back the **data** — captures, loaded sets, calibration, units,
  channel labels, any saved modal fit — plus whatever analysis is
  already part of the document (see derived-data save below: pressing
  Save materialises the FFT and TF views into it, and they ride the
  journal from then on). Analysis computed but never saved is not in the
  document: re-run it (fast on the native engine).
- **`dvma.launch(settings)` — the notebook front door**, successor to the
  removed `dvma.Logger`. Starts the whole serve stack — acquisition
  bridge, native `/engine` compute host, session journal, embedded UI —
  on a background thread with its own event loop inside the kernel
  process, opens the browser, prints the URL and returns a `Session`. So
  it works identically from a plain script and from inside Jupyter, whose
  kernel already runs a loop of its own. `session.data` materialises a
  fresh `DataSet` from the session on every access, captures included;
  `session.push(data)` hands data back and connected apps offer to reload
  rather than silently replacing what is on screen; `session.close()`
  stops the server (context-manager supported, and `session.url` is the
  address). Push **merges by id** instead of replacing: an item carrying
  a `unique_id` replaces the stored copy *in place*, so pull → modify →
  push updates data where it sits, while a newly built item appends.
  Every kind mints one (see the derived-data entry below), so pushing an
  unmodified pull is a no-op. `MySettings` prefills Setup exactly as
  `--settings` does.
  `pydvma-serve --open` remains the same server without a kernel handle,
  and the `dvma.Logger` / `dvma.Oscilloscope` tombstones now point here.
- **Save Dataset stores data *with* its processing.** Saving now
  materialises the analysis you computed into the document itself: every
  FFT becomes a real `FreqData` and every transfer function a real
  `TfData` (coherence included), linked to the measurement it came from
  and readable straight back in Python — `data.freq_data_list` is
  populated by a file the app saved. Each stored result records the
  analysis settings that produced it (`source_settings`) and a signature
  of the **source samples** it was computed from (`source_signature`: an
  FNV-1a-64 hash of the samples plus the rate, computed identically in
  Python and in the browser and pinned by shared known-answer vectors).
  Re-saving replaces by lineage, so a measurement owns one FFT and one
  TF however many times you save; a session that has been saved carries
  its results through the journal and through `session.data` too.
  Saving also posts the updated session to `pydvma-serve` immediately, so
  the results are in the journal from the moment the file is written — a
  tab-close restore brings them back, and `session.data` in a notebook
  sees them. Deliberately narrow for now: PSD/cross-spectra are not
  materialised, and neither is an ensemble ("across sets") transfer
  function — it has many sources, and a single-source stamp could not
  honestly report staleness.
- **Every item carries its own `unique_id`.** `FreqData`, `TfData`,
  `CrossSpecData`, `SonoData`, `ModalData` and `MetaData` all mint one at
  construction, exactly as `TimeData` always has, and the app stamps one
  on every item it materialises *and* on the modal fit it persists
  (stable across re-saves, and preserved when it adopts an item written
  by python). `Session.push` merges by id, so this is what makes a
  notebook pull → push-back of an unchanged session a genuine no-op
  instead of appending a second copy of every spectrum — and of the modal
  fit. Optional in the container, so files written before this load
  unchanged — with no id, and therefore still duplicating on a repeated
  push; recompute or re-Save to give them one.
- **Broken compute chains are flagged, not silently trusted.** If a
  measurement's time data changed after a result was stored — a
  resample, a Clean Impulse, or an edit pushed back from a notebook —
  loading the file shows a **⚠ source changed** badge on that
  measurement's tray card; clicking it rederives exactly the affected
  views and the badge clears. Files with no signature (anything saved by
  an earlier pydvma) are never flagged.
- **"Include sonogram data?" on Save.** A sonogram is stored only when
  you say so, because the view is one channel's picture while the file
  wants the full complex sonogram — an extra transform and a bigger
  file. The prompt appears only when a sonogram was actually computed
  this session (never in a session that did not open the Sonogram
  stage, and never on autosave or the journal), offers **This channel**
  (the default; stores just that channel, so the cost matches the
  picture), **All channels** or **Don't include**, and does not ask
  again while the stored sonogram is still current. A refusal from the
  memory preflight reports itself and the save completes without it.
- **"Choose sets…" — save or export a subset.** Save Dataset, Export
  Matlab and Export CSV are now split controls: the button still means
  everything, and the ▾ opens a tick list of measurements. A subset save
  writes the chosen measurements plus everything derived from them
  (spectra, transfer functions, a modal fit spanning them) and nothing
  else. The pick is per-invocation, starts all-ticked every time, and is
  deliberately independent of what is shown or hidden on the plot.
- **Python subset parity**: `DataSet.subset(sets)` returns a new dataset
  holding the chosen measurements and every item derived from them
  (items are shared, not copied), and `save_data(..., sets=[…])` writes
  that subset — the notebook counterpart of Choose sets….

### Changed

- **Engine ops live in the package.** The compute glue the browser
  worker used to bundle privately is now `pydvma.engine`, shipped in
  the wheel and shared verbatim by both engine hosts (dev note:
  engine-op edits need `npm run vendor:wheels` before the browser sees
  them).
- **`legacy_to_dvma` / `mat_to_dvma` use real temp dirs** instead of
  fixed `/tmp` paths (Windows-safe, collision-safe under the native
  host).

## 2.3.0 — 2026-08-12

Makes the sound card a device you can *name* rather than index, and
says plainly whether its readings are volts. Adds the first fixed-gain
interface profile (ESI U24 XL), characterised on both macOS and
Windows.

### Added

- **Device discovery** — `dvma.list_available_devices()` and
  `pydvma-serve --list-devices`. One block per *physical* device rather
  than one line per enumeration slot: backends ranked with the
  recommended one marked, the hardware's rate ladder shown separately
  from what each backend actually **delivers**, and an explicit
  calibration status — **CHARACTERISED** (full scale known, `VmaxSC`
  derived, readings are volts), **NEEDS GAIN** (model known, analogue
  gain must be stated), or **uncalibrated** (`VmaxSC=1.0` is a
  placeholder and readings are full-scale units). An assumed voltage
  scale can no longer pass for a measured one.
- **Select a device by name** — `MySettings(device='U24XL')` resolves a
  name substring and picks the backend that can deliver the requested
  sample rate, reporting the reason. It refuses to guess between two
  real devices. Resolution falls back to the device table's profile
  label when the raw driver name misses, so `device='ESI U24 XL'`
  works on macOS *and* Windows even though the same box enumerates as
  `U24XL with SPDIF I/O` on one and `Line (U24XL with SPDIF I/O)` on
  the other.
- **ESI U24 XL profile** — the first *fixed-gain* interface in the
  device table. Full scale is constant, so `VmaxSC` is derived with no
  gain to state and Setup drops the gain field. Characterised against a
  calibrated generator: measured full scale agrees with the published
  +4.7 dBu to 0.1 dB.
- **Windows endpoint-volume pinning** (`_win_audio.py`) — the
  counterpart to `_coreaudio.py`, so a stray OS-level input volume
  cannot silently rescale a capture.

### Changed

- **Device identity is (name, host API), not an enumeration index.**
  Indices reorder on Windows as backends appear and disappear — the
  same U24 XL moved from 36 to 27 with no hardware change. The Python
  and CLI paths now get the same protection the bridge had.
- `native_input_rates` answers on Windows as well as macOS, and the
  device's true maximum rate propagates to the Setup sample-rate list.
- Setup shows one row per device with an "all backends" control and the
  calibration line; the input dropdown lists only capture endpoints
  (38 rows → 11 on the Windows test bench).

### Fixed

- **macOS silently parked the U24 XL at 16 bits** and reset that on
  every rate change, and its "input gain" is a hidden digital volume.
  Both are now pinned per capture and restored on close, as the clock
  already was.
- **Install docs named the wrong extra for sound cards.** The bridge is
  advertised as driving "soundcard or NI-DAQ", but `pydvma[serve]`
  installs only `websockets` — an acquisition backend that is absent is
  skipped *silently*, so a soundcard user following the headline command
  got a bridge that listed no audio devices and said nothing about why.
  The documented command is now `pydvma[serve,soundcard]`.

## 2.2.0 — 2026-08-11

Supersedes 2.1.0 on PyPI (2.1.0 was tagged but never uploaded): adds
the input-scaling verification tool and the Windows/NI hardware-
verification round's fixes.

### Added

- **`verify_input_scaling`** — absolute input-chain verification
  against a source of known level: `source='loopback'` plays a known
  tone through the device's own AO (absolute on NI's calibrated AO→AI
  path; chain-consistency on a sound card), or pass a
  **`RigolDG1022Z`** instance (new SCPI wrapper, pyvisa) to command an
  external calibrated generator — the only way to verify a sound card
  whose loopback is digital. Robust windowed-periodogram tone
  estimation; per-channel PASS/FAIL table.

### Changed

- **BLA commanded-drive mode is disabled on all paths.** Hardware
  measurement (USB-6212, routed AI sample clock) showed the AO start
  offset is random per capture even on shared-clock devices, so an
  analytic commanded reference would corrupt the noise/nonlinearity
  separation. Measured-x — the default, and the method's own
  recommendation — is the sole mode; the UI explains why.
- The 9234's oversample default ('lowest') is hardware-confirmed:
  alias rejection holds and the in-band noise cost is +3.0 dB.

### Fixed

- Scarlett 2i2 device-profile resolution on Windows (WDM-KS sibling
  naming), so the loopback-channel warning, gain-derived calibrated
  volts and serve capabilities now work there too (calibration
  re-confirmed on Windows to −0.108 dB).

## 2.1.0 — 2026-08-11

A month of lab-testing feedback rounds plus two feature arcs: sound-
card capture-rate correctness (Focusrite Scarlett class) and the
headline **noise/nonlinearity separation (Schoukens BLA)** workflow.
No breaking changes.

### Added

- **Nonlin stage (web logger): Schoukens BLA noise/nonlinearity
  separation.** Design a seeded random-phase multisine (band, Δf shown
  as samples *and* seconds, RMS level, M realisations × P periods +
  transient periods), run M×n orthogonal experiments on any
  acquisition path (browser audio, `pydvma-serve` soundcard or NI),
  and get one Best-Linear-Approximation FRF per excitation with
  `bla_sigma_nl` / `bla_sigma_n` overlays on the TF view and per-band
  verdict lines. SISO and MISO share one n×n solve (non-square
  response counts are first-class); the drive is a measured input
  channel by default, with commanded-drive mode on provably
  shared-clock NI devices. Python API: `multisine_generator`,
  `calculate_bla`, `create_test_bla_captures`; everything round-trips
  `.dvma`. Docs: *Web Logger → Noise & nonlinearity separation*.
- **Frequency navigator** on all frequency-axis views: progressive
  scope ribbon, client-side peak stepping ‹ ›, fitted-mode ticks.
- **Logging digital low-pass** (Setup full): capture oversampled at
  the device max and resample down with a zero-phase Kaiser FIR;
  **Time-view Resample tool** (anti-alias down / band-limited up).
- **Interactive damping panel**: restored Qt decay-fit plot with
  draggable threshold/start lines, plus band decay analysis
  (Butterworth ladder + Schroeder EDC → EDT/T20/T30/T60/band-Q).
- **CWT wavelet-Q slider** with voices/octave auto ladder; sonogram
  log-y and dB|lin heat toggles.
- **Setup gain-derived volts + level check** (soundcard): state the
  interface gain (`input_gain_db`, `input_mode`) and captures scale to
  real volts (verified to 0.1 dB on a Scarlett 2i2); the live monitor
  reports per-channel peak/RMS in volts and says which way to turn the
  knob.
- **Load Data appends** to an existing dataset (the old logger's "Add
  on load"); error toasts pin open until dismissed.
- Modal-fit upgrades: variable-projection **Refine**, linear re-solve
  of global constants, per-mode phase-significance ⚠, divergence
  warning with Undo; fits follow the visible line selection.

### Changed

- **Soundcard captures run at rates the hardware can actually
  produce**: pydvma reads the device's real rate ladder (CoreAudio),
  pins the hardware clock, and captures at a native rate before its
  own anti-alias decimation — `check_input_settings` optimism no
  longer silently varies the alias rejection. Delta-sigma devices
  (9234, audio interfaces) default to the lowest adequate native rate;
  unfiltered NI multiplexers (6003/6212) keep capturing at the device
  max.
- Devices are followed **by name, not enumeration index**, when
  PortAudio re-orders the device list mid-session (the bridge
  re-resolves and reports; a vanished device refuses rather than
  recording the wrong input).
- Legends and coherence export with figures per their toggles; every
  damping chart saves as its own PNG; Bode exports composite both
  panes.

### Fixed

- JW-logger V2.9a `.mat` time-file import (no-`npts` layout) and
  coherence columns importing as fake TF channels.
- Multiplexed NI aggregate-rate division (`max_input_fs`), AO
  shared-clock mis-rating with `lpf_on`, `resample_to_fs` missing
  exact ratios for coerced capture rates, bridge output defaults
  sending a DC pulse, a soundcard stream leak on reconfigure, and an
  AO-rate clamp for AO-limited devices (6003).
- Security: dompurify and postcss/nanoid lockfile bumps (Dependabot);
  `npm audit` clean.

## 2.0.0 — 2026-07-08

First release since the browser-based **web logger** replaced the
removed Qt desktop GUI. Because the desktop `Logger`/`Oscilloscope`
API is gone, this is a breaking change and warrants the major bump.
PyPI remains the package channel (`pip install pydvma`); GitHub Pages
serves only the hosted app and documentation.

### Breaking

- **The Qt desktop GUI has been removed.** `pydvma/gui.py` and the
  orphaned `oscilloscope.py` / `logger_tester.py` are deleted along
  with the Qt-only tests.
- **The `[qt]` extra is gone.** `pip install pydvma[qt]` now errors on
  an unknown extra — the honest signal that the desktop GUI is retired.
  Use `pip install pydvma[serve]` + `pydvma-serve` instead.
- **`dvma.Logger` and `dvma.Oscilloscope` now raise an actionable
  tombstone** on access, pointing at the web logger and the migration
  docs.
- The last version that shipped the Qt GUI is the **`qt-final`** git
  tag — revert there if the desktop logger is ever needed.

### Added — the web logger

- **Three ways to run it:**
  - **Pages app** (no install) — analysis + Web Audio soundcard
    acquisition in the browser, at
    <https://torebutlin.github.io/pydvma/app/>.
  - **`pydvma-serve` local bridge** — `pip install pydvma[serve]`
    then `pydvma-serve` serves the wheel-embedded UI and bridges to
    local hardware. Drivers: `mock`, `soundcard`, `nidaqmx`.
    NI acquisition is hardware-verified (multi-channel capture,
    sample-exact pretrigger, output stimulus sweep).
  - **JupyterLite** — the analysis core running under Pyodide.
- **Acquisition:** basic/full Setup, capability-clamped NI options
  (IEPE, terminal config, sample-rate ladders, voltage rails),
  armed pretrigger with editable sample count (browser and bridge),
  output stimulus generator (`signal_generator` parity), persistent
  mini-oscilloscope and a Live scope (FFT / Welch PSD).
- **Analysis:** FFT, PSD, cross-spectrum pair (E[X*Y]),
  transfer function + coherence, Clean Impulse; sonogram via STFT
  **and CWT** (dependency-free Morlet) with damping fits;
  unit-aware axes and live recompute.
- **Modal fitting:** Fit 1/2/3, **multi-set shared poles**
  (joint `TfDataList` fit), Reject, **Refine** (auto-revert),
  per-mode mute/delete/undo; fits render as tray cards and persist in
  `.dvma` as Python-readable `ModalData`.
- **Scaling:** **Best Match** (via calibration factors) plus a
  non-destructive **x(iω)^p display transform**; calibration dialog
  (sensitivity + units).
- **Export:** `.dvma`, MATLAB `.mat`, CSV (parity with the file API),
  and theme-invariant PNG/PDF figures.
- **UI:** hover-expand axis toolbar with undo/redo history,
  draggable Nyquist/Bode/coherence axis navigation, and a no-flash
  **dark theme** toggle.
- Legacy files continue to load (2019 pre-list pickles are
  normalised; derived kinds seed views; orphan-TF convention).

### Documentation

- A full **Web Logger** section is published on the docs site,
  including a migration guide from the retired Qt GUI:
  <https://torebutlin.github.io/pydvma/web-logger/>

## 1.5.0 and earlier

Pre-2.0.0 history (the notebook + Qt-GUI era) is not itemised here.
See the git log and the `v1.5.0`, `v1.4.0`, … release tags, and the
`qt-final` tag for the last Qt-GUI commit.
