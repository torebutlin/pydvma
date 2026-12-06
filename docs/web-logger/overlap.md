# Modal overlap

!!! warning "Experimental"
    The **Overlap** stage is hidden and under validation. It appears only
    when the app is opened with `?overlap=1` added to its address (for
    example `https://torebutlin.github.io/pydvma/app/?overlap=1`, or the same
    after the address of a locally served app). Without the flag the app is
    unchanged. The numbers, wording and Python API may change.

The Overlap stage reads a measured transfer function, band by band, and
estimates four things about the structure it came from:

- the **modal overlap** `m = n·η·f`, which says whether neighbouring
  resonances merge (`m` well above 1) or stand apart (`m` well below 1);
- the **loss factor** `η = 2ζ`, which is also `1/Q`, and from it the decay
  time `T60 = 2.2/(f·η)`;
- the **modal density** `n`, in modes per hertz, shown as its inverse, the
  mean **mode spacing** `1/n` in hertz;
- the **mass** `M`, for a calibrated driving-point measurement.

It needs no mode fit to give these, and it works at frequencies where the
modes are too close to fit one by one. Where modes are separate the stage
counts and fits them instead, and says so. The method is described under
[the literature](#the-literature) below; the Python functions are in the
[overlap API page](../api/overlap.md).

## Getting there

Overlap works on the transfer-function lines in the legend or the tray, as
the [Fit stage](modal-fitting.md) does. Load or measure a set with a transfer
function, compute it on the [TF stage](analysis.md#tf-transfer-functions),
and open the stage from the tab bar (it sits after Fit). With the flag set
and no TF line showing, the card says *show a TF line in the legend or
tray*, and **Calc** stays disabled.

To try it without lab data, load the synthetic set
`webui/tests/fixtures/overlap_point.dvma` from the repository (**Load
data**). It is one driving-point mobility, set `synthetic point`, built with
modal density 0.02 per hertz, `η = 0.02` and a mass of 2.0 kg, so every band
has a known answer.

## The card

The card holds the controls. The first estimate waits for **Calc**; once
there is a result, changing any control recomputes it after a short pause
(**Calc** still runs it at once). Showing or hiding lines, a recomputed TF
or a changed modal fit recomputes it too: after the same pause while the
stage is open, or once when it is next opened. **Stop** ends a long
calculation.

| Control | What it does |
|---|---|
| **lines** | How many TF lines will be estimated: those visible in the legend or tray. Lines the tool cannot take are listed as *left out*. |
| **estimate** | **each** estimates every line on its own. **pooled** also estimates the lines together, as one structure measured several times; it needs two or more lines of one kind on one frequency axis, and is greyed out with the reason when it cannot run. |
| **kind** | **point** is a driving-point measurement (force and motion at one place); **transfer** is a measurement between two places. **auto** decides from the data: a driving-point mobility has a positive real part. A ⚠ appears when a line leans one way without being clear. |
| **measured as** | Whether the TF is acceleration, velocity or displacement per newton. **auto** takes the type the data suggest when the line is a point FRF, and otherwise the measurement type set on the [Fit card](modal-fitting.md), acceleration unless it was changed there (a transfer FRF suggests none, and none is taken with **kind** set to transfer). The type changes the answer, so check it. |
| **bands** | Octave or one-third-octave bands. |
| **spacing** | The statistics of the mode spacing assumed when reading the fluctuation of the response: **irregular (W&L)**, the default and the one expected of a structure of ordinary shape, **random**, or **even**. |
| **α** | The kurtosis of the mode shapes at the measurement point; 3 for Gaussian shapes. A hint shows the value the fitted modes suggest, but it is never applied for you. Its smallest value depends on the spacing. |
| **⋯ more** | **f range**, the lowest and highest frequency to analyse (set both or neither; blank takes a range from the data), and **from decay**, which also estimates η from the decay of each band's impulse response (slower). |

## The charts

Five charts share one logarithmic frequency axis and are stacked:

1. **Mobility** |Y| in dB, the response the estimates are made from.
2. **Loss factor** η, with a toggle to read it as **Q** or as **T60**.
3. **Modal overlap** m, with a dashed line at m = 1.
4. **Mode spacing** 1/n.
5. **Mass** M, in kilograms, when the line is a calibrated point
   measurement.

One marker per band, with the estimate's 16th to 84th percentile interval as
a whisker. The markers say where a number came from:

| Marker | Meaning |
|---|---|
| ● | The headline estimate. In the loss-factor chart it is the correlation width; in the m and spacing charts it is the estimate the band's regime uses; in the mass chart it is the only marker. |
| ○ | In the loss-factor chart, η from the band's decay; in the m and spacing charts, the Re+Im check, a second reading of m from a point FRF's real and imaginary fluctuation. |
| × | The peak count: m or spacing worked out from the prominent maxima found in the band. |
| + | The fitted modes: the same quantity from the modes of the current [modal fit](modal-fitting.md), when there is one. |
| faded | A route that the band's regime does not use, drawn for comparison. |
| caret ▸ | An open interval: the whisker runs to the frame edge because that end is unbounded or off the scale. |

A line's colour is its colour in the legend. When the result has a pooled
line it is drawn in the text colour, with the individual lines faint behind
it.

Click a band in any chart to select it in all five and read its numbers
below. Drag across a chart to zoom all five to that range; double-click to
reset the zoom. Selection and zoom are not part of the undo history.

## The six regimes

Each band is assigned one regime, which says where its headline values come
from. The band is shaded in all five charts, and a key under the mobility
chart names the shades.

| Display name | Shading | Meaning |
|---|---|---|
| **statistical** | none | Enough modes overlap for the variance route: m comes from the fluctuation of the response, and n = m/(η·f). |
| **undecided** | very faint grey | The same values as statistical, but the interval on m reaches below the level at which the peaks stand apart (m about 0.5), so the peaks may be separate. Read the interval. |
| **separate peaks** | faint grey | The peaks are separate, or too few modes are expected for the variance route. n comes from the peak count (or from the fitted modes when fewer than a few peaks are found), and m = n·η·f. |
| **under-resolved** | grey, hatched | The correlation width is only a few frequency bins, so η and the correlation cannot be trusted. n comes from the peak count. A finer frequency resolution is needed. |
| **empty** | grey | Too few bins, no measurable correlation, or too few peaks. No headline values. |
| **noise** | amber | The band is at the noise floor, or reads like it. No headline values. |

## The readout

Under the charts the selected band is summarised on one line: centre
frequency, band edges, regime, `η`, `m` and `spacing` (each with its
interval where it has one), the peak count against the count expected at
that overlap, and `M`. A second line gives the reason for the regime, and
for a missing mass or an unusual reading. **‹** and **›** step through the
lines (and the pooled line), and the readout always names the line it shows.

A value written `m ≥ 2.1` is a lower bound: the statistic had reached the
flat part of its calibration, where it can no longer tell large m from larger.

## The evidence view

**show evidence** opens, between the charts and the readout, the numbers
behind the selected band, so that an estimate can be judged rather than
trusted:

- the **correlation**: the autocorrelation of the band's fluctuation in
  |Y|² against the lag in hertz, with the Lorentzian fitted to it, whose
  width gives η;
- the **calibration curve**: the band's fluctuation statistic against the
  simulated curve for m (with its spread, and the curves for the other
  spacing models in faint dashes), where m is read off;
- the **peaks**: the band's |Y| with the counted peaks marked, and the
  fitted modes where there are some, against the number expected.

Each panel has a caption saying what it shows, and the view steps to the
neighbouring bands. For a pooled line the panels show the lines' combined
correlation and median statistic.

## Saving

- Each chart and each evidence panel has a save button in its header. The
  figure is written as a print figure (the same serif face, line weights
  and legend placement as other saved figures, 160 mm wide by default),
  as the PNG and PDF formats ticked in the **Export** stage.
- The header's **Save Figure** saves the five charts stacked as one figure.
- **band table CSV** (a button above the charts) saves the table of
  bands as a CSV file: one row per line and band, with the regime, the
  estimates and their intervals, the peak counts and the reasons.

Saved figures show the full band range, not the current zoom.

## Limits found in validation

The stage was validated on synthetic structures, where the answers are
known, and on a set of measured responses of beams, plates, instruments
and brake components. The synthetic checks are met within the stated
intervals, though some only narrowly. On measured data these limits matter:

- **Noise without a reference.** The stage can tell a noisy band from a
  structural one only if it has a time record of an impulse test (the
  excitation force, from which the noise floor is found) or a coherence.
  A transfer function loaded without either has no noise reference. Noise
  then adds fluctuation that reads as many overlapping modes. The stage
  marks a band **noise** when its statistic reads at the very top of the
  calibration, which catches much of it, but a noisy band can still pass as
  **statistical** with a plausible m. Keep the coherence, or compute the TF
  from an impulse record, when the high-frequency bands matter.
- **A sparse structure with no reference.** The same missing reference
  affects a structure whose modes are far apart, such as a beam. In one
  measured beam response with no time record or coherence, the estimator
  read m near 1 above 3 kHz where its modes are about 300 Hz apart, and a
  mode spacing of 30 to 90 Hz. Peaks counted over a band that holds only
  two or three of them also read the spacing short. Bands with one peak
  are marked **empty**.
- **Small R.** The fluctuation statistic is poor when a band holds only a
  few half-power widths, which happens at light damping with a fine
  resolution. A band is called **statistical** only if the whole interval
  on m lies above the level where peaks separate; otherwise it is
  **undecided**, and the intervals there are wide (often open below).
- **Masses hidden.** A band's mass is shown only if its interval lies within
  a factor of 4. Many single-band masses on measured instruments fail that
  test, so the mass chart is often sparse. The reason is in the readout.
- **Low masses in separate bands.** Near m of about 1, where the peaks start
  to merge, the peak count undercounts the modes, so n and with it the mass
  read low (about 0.13 to 0.26 of the true value in one synthetic case),
  while the real part of the mobility is accurate. The mass is shown there,
  because hiding it would hide the symptom, but a **separate** band with a
  mass near m of 1 should not be trusted to better than a factor of several.
- **Mass interval at few modes.** The mass interval carries the density's
  uncertainty only, not the scatter of the mean real part of the mobility
  when a band holds a few modes, so in such bands it is narrower than the
  true error. A fix in the estimator is open.
- **The kind.** A driving-point mobility has a positive real part, and 'auto'
  asks for it on nine bins in ten. A structure measured at a point with a
  sensor that does not give a clean positive real part, or a type chosen
  wrongly, reads as transfer, and then no mass is given. A line that
  leans (at least 60 % one sign) without reaching the limit is flagged
  with a ⚠, read as transfer, and its reason says to set **kind** to
  point if it is a point measurement. Setting **measured as** correctly
  matters as much, since the type changes the mobility across each band.
- **η in statistical and undecided bands** has no independent fit to be
  checked against. Against band decay it read about 1.4 to 1.9 times high
  in validation, consistently, with a long upper tail.
- **α.** The fitted modes suggest values of α mostly below 3, with few modes
  behind each, so the default of 3 is kept.

## The literature

The estimators follow these sources; the Python docstrings cite them too.

- J. Woodhouse and R. S. Langley (2012). Interpreting the input admittance
  of violins and guitars. *Acta Acustica united with Acustica* 98, 611-628.
  The direct field, the conductance and the real-part and imaginary-part
  variance relation, and the variance of the real part of a point mobility.
- M. R. Schroeder (1962). Frequency-correlation functions of frequency
  responses in rooms. *J. Acoust. Soc. Am.* 34, 1819-1823. The correlation
  width.
- M. R. Schroeder and K. H. Kuttruff (1962). On frequency response curves in
  rooms. *J. Acoust. Soc. Am.* 34, 76-80. The spacing of maxima.
- R. H. Lyon (1969). Statistical analysis of power injection and response in
  structures and rooms. *J. Acoust. Soc. Am.* 45, 545-565.
- R. S. Langley and A. W. M. Brown (2004). The ensemble statistics of the
  energy of a random system subjected to harmonic excitation. *J. Sound
  Vib.* 275, 823-846.
