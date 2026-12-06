# Overlap estimator: validation on lab data

2026-12-06. `pydvma.overlap` (experimental), estimator version 1. Written by `dev/overlap/validate.py`; the summary, the synthetic acceptance quote and the findings are written by hand. The data are untracked and are named here only by generic labels.

## Summary for the maintainer

<!-- hand:summary -->
Nineteen files, 104 lines, 2313 line-bands (third octaves over each line's analysis range): 1225 empty (53 %), 487 separate, 348 noise, 70 statistical, 88 undecided, 95 under-resolved. The estimator ran on every line without an exception. Most important first:

**Round 2 (2026-12-06): four changes after the first reading of this report** (rulings R67–R77), each counted in the generated section "Table-top noise, 'undecided', hidden masses and an undecided kind" below:

- **Table-top noise (R67, finding 1(a)).** With no time record and no usable coherence, a band whose variance reads a lower bound at the top of the tables (30) is now 'noise', reason "noise, no modes, or a high overlap". 38 line-bands moved: 32 brake (all 24 pin bands above 2 kHz that read m ≥ 30, 4 more pin bands below 2 kHz, 4 disc bands), 4 ruler, 1 3C6, 1 cello. 7 pooled bands moved: the five H11 asym bands and the H11 sym band of finding 1, and H12 at 39 811 Hz. It does **not** catch the beam above 3 kHz, which reads m ≈ 1, not at the table top (finding 1(b) stays open). Its cost on synthetic data: 3 of 30 transfer seeds at m = 3, R = 10 now read 'noise' (the transfer statistic reaches the table top by m ≈ 3 there), and 1 of 30 at m = 0.3.
- **'undecided' (R68, finding 2(a)).** A 'statistical' band whose 16–84 % m interval reaches below 0.5 keeps its values and is labelled 'undecided': 88 of the 158 line-bands with a variance m, among them all 31 instrument and ruler point bands whose interval was open below the grid. At R = 10 most synthetic bands with a variance m are now 'undecided' (point m = 1–10: 14–17 of 16–25 seeds; transfer m = 1 and 3: 13 of 14 and 15 of 16).
- **Masses only within ×4 (R70, finding 2(c)).** 98 of the 132 instrument line-bands that had a mass now hide it, the 11–23 kg single-band masses among them. None of the violin-like admittance's seven compared bands keeps a mass. A narrow interval does not make a mass right: the largest left are 10 kg (keyboard ch2, an 'under-resolved' band at 200 Hz, [5.9, 14]) and 3.1 and 4.8 kg in two banjo-head 'statistical' bands, where that head's other bands read 0.008–0.06 kg. Masses in 'separate' bands stay (R77); where they read low the error is in n (finding 22).
- **`kind_undecided` (R71, finding 4(b)).** A line read as transfer with a point fraction of at least 0.6 or at most 0.4 is flagged: 21 of 104 lines. It catches only 2 of the 10 brake H11 lines (asym ch3 0.60, ch4 0.62); the other eight read 0.56–0.59 and are not flagged. No H12 line, the only lines transfer by name, is flagged. The other 19 flagged lines are lines whose kind no name states (12 of the 56 4C6 lines, all three 3C6 lines, beam ch2 0.87, brake disc ch0 0.37 and ch2 0.80, ruler ch4 0.60), and these data do not say whether any of them is a point FRF. Some may be: the disc's three lines read 0.37, 0.495 and 0.80, one at one half and two away from it as in the pin sets (H12 0.48–0.50, H11 0.56–0.62, H22 0.91–0.99), and beam ch2 sits on the point edge. So the flag is untested beyond the H11 lines, where it catches 2 of 10.

**What misses, and needs a decision**

1. **Noise reads as overlap when there is no noise reference.** Fourteen of the nineteen files carry neither an impulse time record nor a useful coherence (only the four 4C6/3C6 impulse files have the first, only the guitar the second). There a band of measurement noise came out 'statistical' with m at the top of the tables (≥ 30): 24 of the 234 brake-pin line-bands above 2 kHz did, and the pins' pooled bands at 4–10 kHz read m ≥ 30. The beam above 3 kHz reads m ≈ 1 with a spacing of 28–90 Hz, where its modes are ~300 Hz apart and the true m is about 0.2. The brief's expectation that pin bands above ~2 kHz come out 'noise' or 'under-resolved' was missed (none 'noise', 1 'under-resolved', 180 'empty', 39 'statistical', 14 'separate'). **Round 2 (R67) meets it in part:** those 24 bands and the pooled H11 bands are now 'noise', and above 2 kHz the 234 pin line-bands read 180 empty, 24 noise, 14 separate, 12 undecided, 3 statistical, 1 under-resolved. The beam is not caught. Decision still open: judging noise without a reference from the data themselves (finding 1(b)).
2. **m and the mass in bands with a variance m are too uncertain per band to meet a factor-2 criterion.** Against the paper's violin (the unnamed admittance, which has a bridge hill), m is within ×2 of Fig 6 in 2/7 bands, and Fig 6 lies inside our 16–84 % interval in 3/7 (five of the seven bands are now 'undecided'). The spacing is within ×2 in 3/7 on the point value; Fig 7 lies inside our interval in 6/7, but four of those six intervals are open above (1/n is only bounded below). The mass was within ×2 in 3/7; since R70 none of the seven shows a mass, every interval being wider than ×4. Of the instrument and ruler point bands with a variance m, 42/86 are now 'undecided' (31 of them open below the tables' grid, m_lo = 0; over every point line, the brake H22 lines included, 44/89 and 33). Masses ran up to 11 kg (guitar), 12 kg (cello) and 23 kg (keyboard) in single bands; R70 hides those (98 of 132 instrument masses hidden), but a 10 kg keyboard mass and 3.1–4.8 kg banjo-head masses stay (summary of round 2 above). Re⟨Y⟩, by contrast, is within ×2 in every band (violin 7/7, guitar 8/8).
3. **The default `f_range` hid the instruments; the floor is fixed (R57), the top is not.** The old floor, 3000·Δf, was 3.7 kHz for the 1.22 Hz instrument files, and both cellos came out all 'empty'. The default now starts at the lower edge of the lowest band holding `MIN_BAND_BINS` bins on the finest line's axis, as this report's analysis range does: 178 Hz for the cellos (6 'statistical' bands each by default before round 2; since R67 the cellos' default range gives cello-1 1 'statistical' and 5 table-top 'noise' bands, cello-2 6 'noise', the bands above their trustworthy top), and for the 4C6, 3C6 and brake files the analysis range to within a few Hz (the report's floor is never below 20 Hz). The top is still 0.45·fs, which runs past the part of the instrument FRFs that can be trusted: there Re H changes sign, 'auto' suggests no type and falls back to 'acc', and four lines that are point by name (both cellos, the unnamed admittance, one keyboard line) read 'transfer' by default at 0.18–0.31 (0.70–0.90 with `fallback_type='vel'`). Two of them (the admittance and that keyboard line) read point under the old default, but as 'dsp': the old floor left only the top of the axis, where Im H < 0 on 0.9 of the bins. So by default the kind of those four lines is still a miss; this report runs every line over its own analysis range.
4. **'auto' cannot tell the measured-as type of a transfer FRF** and falls back to 'acc': it suggests a type only when one makes Re Y one-signed on 0.9 of the bins. The peak fits support 'vel' for the brake disc (median phase 14° as 'vel', 82° as 'acc'), the brake H11 sym set (9° against 34°), three of the four H12 lines, and both 3C6 files (20° against 69–71°). The H11 asym set is split (vel 2, acc 3; 30° against 31°), and the one H22 line with fits leans 'acc' (32° against 50°, both above the 30° acceptance), while the H22 sign pattern reads as a 'vel' point FRF (0.91–0.99 as 'vel', 0.69–0.72 as 'acc'). The core now takes a `fallback_type` keyword (R58, default 'acc'), so a caller who knows the type can give it; 'auto' still suggests nothing for a transfer FRF, and this report keeps the default.
5. **The brake pin H11 lines are classed transfer whatever the type or range.** They are point by name. With 'auto', which resolves 'acc' for them, they read 0.56–0.62 over the analysis range and 0.30–0.43 at 0.5–8 kHz (9 of 10 lines as 'acc'). Forced to 'vel', the type the sym set's fits support, they read 0.59–0.86 and 0.69–0.96, with 1 of 10 classed point. So 10 of the 25 lines that are point by name are classed transfer, and `POINT_FRACTION = 0.9` does not pass them even with the type set. Round 2 (R71) flags only 2 of the 10 `kind_undecided` (asym ch3 0.60, ch4 0.62). The H12 lines (transfer by name) read 0.48–0.50 as 'acc' but 0.16–0.18 as 'vel': 0.32–0.34 from one half, nearly as far as the best H11 line (0.36). The earlier reading of this report, a noisy top decade diluting the vote, is withdrawn: with 'auto' the 0.5–8 kHz fraction is lower, not higher. The cause is not established (finding 4).
6. **Sparse structures come out 'empty', not 'separate', and the estimator does not follow the beam's spacing.** The beam and the pins hold 0–1 mode per third octave, and a one-peak band is 'empty' ("fewer than 2 peaks"); the beam is 'separate' in only 8 of its 72 line-bands. In each of those 8, 1/n is just the band width over a count of 2 or 3 peaks, so it grows as f^0.92 across 398–2512 Hz, where an independent list of the beam's modes is spaced as f^0.53. It reads 0.43–0.61× the listed spacing at 398–794 Hz and 0.93× at 1995 Hz.
7. **Band decay is over budget:** 2.1 s on the beam set (3 × 262 145 bins) against 1 s. The default call (no decay) takes 0.45 s (0.52 s in the first run; its range now starts at 28 Hz, not 572 Hz).

**What works, with its limits**

- **η in 'separate' bands is right on the median, not per band.** Against the files' own, independent fits (32 bands, all 4C6), the median η/2ζ is 1.14 (16–84 % 0.96–1.94), with 66 % of bands within 1.5× and 84 % within 2×. Against the peak fits this report made, it is 0.93 (0.57–1.27) over 60 bands, 70 % within 1.5×. Those fits are partly circular: they fit the estimator's own counted peaks, in windows of 5 of its correlation widths, and only in the bands it called 'separate' or 'under-resolved'. The blended 1.02 over 92 bands mixes the two sources.
- **The resolution gate is in the right place.** It flagged 'under-resolved' all 25 bands whose fitted width is under 3 bins (23 of them against the files' own fits). It splits the 27 bands at 3–6 bins well: the 13 it flagged read η at 0.54 of the fit (median), and the 14 it passed as 'separate' read 0.98. It flagged 1 of the 5 bands at 6–9 bins and none above 9 bins. Only 4 % of all line-bands are 'under-resolved'.
- **The noise gate works when it has a reference:** the 4C6 impulse records mark the bands below ~130 Hz (one file) and above 5 kHz (the other) 'noise', and the guitar's coherence marks its top three bands.
- **Kind, where the type suits:** every instrument admittance (11 lines) and the H22 lines (4) read point at 0.91–1.00 with 'vel', which 'auto' picks for them (as the instrument fits do). The H12 lines are classed transfer under every type and range tried.
- **Native speed** of the default call is well inside the budget (beam set 0.45 s, one 4C6 line 0.012 s, `evidence` 1 ms).

**Not testable on these data**

- **The ensemble (ergodicity) check.** No lab set gives a trustworthy 'statistical' band in a random ensemble. Before round 2 all ten pooled 'statistical' bands were in the brake-pin sets, which carry no noise reference (table at the end of Reference B):
  - The mass sets' four bands (H12 at 19 953, 25 119 and 39 811 Hz; H22 at 39 811 Hz) read an across-line relative variance only 0.06–0.17 of the along-frequency r. Their lines are small perturbations of one structure, not an ensemble. Since round 2, H12 at 39 811 Hz (m ≥ 30) is 'noise' and H22 at 39 811 Hz is 'undecided' (0.65 [0.43, 0.74]), so three bands with a variance m are left.
  - The H11 sets' six bands (asym at 501, 3981, 5012, 7943 and 10 000 Hz; sym at 2512 Hz) read 1.8–11. Each read m at the table top (≥ 30) in a file with no noise reference, which is the pattern of finding 1; they were set aside as probably noise, and R67 now reads all six 'noise'.
- **η in bands with a variance m.** These bands get no fits by design (only 'separate' and 'under-resolved' bands are fitted). Against the band decay, η reads 1.70× (16–84 % 1.04–4.92) over the 89 'statistical' or 'undecided' bands with a trusted decay (1.37× over 38 'statistical', 1.93× over 51 'undecided'; before round 2, 1.70× over 98 'statistical'), and the band decay itself reads 0.74× the fits. Together these suggest η in these bands about 25 % high, with a long upper tail.

The synthetic acceptance results and their caveats (Task 11) are quoted below. The proposals are in the last section. This report was first written with no estimator code changed. After the final review the estimator changed (rulings R55–R59: constant fills dropped, a reason for every 'statistical' band and a caution near the resolution limit, the default `f_range` floor, `fallback_type`, checks on the inputs), and the report was regenerated. The analysis-range results did not move (no fill lies inside an analysis range, and the caution only adds a note); the datasets table's default-range columns and the timings did. Findings 3, 5, 8, 9 and 18 say what changed. Round 2 (R67–R77, above) changed labels, headline values of the table-top bands and which masses show, not any band's statistics; findings 1, 2, 3, 4, 9, 10, 12 and 18 say what moved, and finding 22 is new.
<!-- /hand:summary -->

## How it was run

- Every line: `estimate_overlap(tf, ch, measurement_type='auto', frf_kind='auto', bands='third-octave', band_decay=True, f_range=<analysis range>, time_data=<impulse record or None>, modal_data=<fit or None>)`.
- Analysis range: from the lowest third-octave band holding `MIN_BAND_BINS` = 32 bins (32·Δf/0.2316, at least 20 Hz) to an upper limit read by eye from |H| and the signs of Re H and Im H (keyboard 5 kHz, banjo head 10 kHz, cellos 10 kHz, the unnamed admittance 5 kHz, ruler 5 kHz, beam 10 kHz; others 0.45·fs), and below any constant fill at the top of the axis. The default range of `estimate_overlap` is also run, for the datasets table.
- Time records: passed only when the force channel is an impulse (half its energy in the loudest 1 % of samples). The noise-excited records are not passed: their tail is response, not a noise floor. One-frame coherences (all 1) are ignored by the estimator.
- Reference A: see the module docstring of the script. Fit window fp ± max(5·w, 5·Δf).
- Pooled ensembles: the 4C6 files and the brake pin sets, `pooled=True` with each line's time record.
- Constants (shipped): MIN_BAND_BINS 32, UNDER_RESOLVED_BINS 3.0, NOISE_MARGIN_DB 10.0, COHERENCE_MIN 0.8, POINT_FRACTION 0.9, KIND_UNDECIDED_FRACTION 0.6, SEPARATE_M 0.5, MASS_MAX_SPREAD 4.0, MIN_EXPECTED_MODES 5, MIN_PEAKS 2, MAX_ITER 5, BOOTSTRAP_DRAWS 500, T60_ETA = 3·ln(10)/π = 2.1988.
- Run time: 85 s for all files (estimates, fits, pooling), this machine.

## Datasets

One row per file. Kind: the lines classed point / transfer, with the range of the point fraction (fraction of bins with Re Y > 0, after the type is resolved). Type: the measured-as types 'auto' resolved to. Regimes are summed over the lines' bands (st statistical, und undecided, sep separate, ur under-resolved, emp empty). "Default" is `estimate_overlap`'s own `f_range`; "analysis" is the range this report uses (below).

| label | lines | Δf (Hz) | kind (fraction) | type | time record | analysis range (Hz) | regimes, analysis range | default range (Hz) | regimes, default range | fit |
|---|---|---|---|---|---|---|---|---|---|---|
| 3C6 p2 noise 2s | 1 | 0.5 | transfer 1 (0.72–0.72) | acc 1 | noise-excited 1 | 69–1350 | sep 3, emp 8, noise 1 | 71–1350 | sep 3, emp 8, noise 1 (kinds: transfer 1) | peaks 1 |
| 3C6 p2 noise 30s | 1 | 0.0333 | transfer 1 (0.7–0.7) | acc 1 | noise-excited 1 | 20–1350 | sep 4, emp 13 | 4–1350 | sep 4, ur 1, emp 19 (kinds: transfer 1) | peaks 1 |
| 3C6 p3 impulse | 1 | 0.167 | transfer 1 (0.24–0.24) | acc 1 | impulse 1 | 23–1350 | st 1, emp 13, noise 2 | 22–1350 | st 1, emp 14, noise 2 (kinds: transfer 1) | none 1 |
| 4C6 plate | 12 | 0.333 | transfer 12 (0.42–0.78) | acc 12 | impulse 12 | 46–1350 | sep 19, emp 106, noise 31 | 45–1350 | sep 19, emp 106, noise 43 (kinds: transfer 12) | peaks 11, none 1 |
| beam | 3 | 0.191 | transfer 3 (0.49–0.87) | acc 3 | none 3 | 26–4762; 26–10000 | st 2, und 8, sep 8, ur 2, emp 52 | 28–45000 | st 3, und 10, sep 9, ur 2, emp 72 (kinds: transfer 3) | none 1, peaks 2 |
| brake disc 2x2 | 3 | 0.381 | transfer 3 (0.37–0.8) | acc 3 | none 3 | 53–45000 | sep 35, ur 1, emp 47, noise 4 | 56–45000 | sep 35, ur 1, emp 47, noise 4 (kinds: transfer 3) | peaks 3 |
| brake pin H11 asym variation | 5 | 0.381 | transfer 5 (0.56–0.62) | acc 5 | none 5 | 53–45000 | sep 6, ur 5, emp 116, noise 18 | 56–45000 | sep 6, ur 5, emp 116, noise 18 (kinds: transfer 5) | none 4, peaks 1 |
| brake pin H11 sym variation | 5 | 0.381 | transfer 5 (0.56–0.57) | acc 5 | none 5 | 53–45000 | und 1, sep 9, ur 10, emp 116, noise 9 | 56–45000 | und 1, sep 9, ur 10, emp 116, noise 9 (kinds: transfer 5) | peaks 5 |
| brake pin H12 mass | 4 | 0.381 | transfer 4 (0.48–0.5) | acc 4 | none 4 | 53–45000 | st 2, und 9, sep 8, ur 2, emp 95 | 56–45000 | st 2, und 9, sep 8, ur 2, emp 95 (kinds: transfer 4) | peaks 3, none 1 |
| brake pin H22 sym mass variation | 4 | 0.381 | point 4 (0.91–0.99) | vel 4 | none 4 | 53–45000 | st 1, und 2, sep 2, emp 110, noise 1 | 56–45000 | st 1, und 2, sep 2, emp 110, noise 1 (kinds: point 4) | none 4 |
| keyboard admittance | 3 | 1.22 | point 3 (1–1) | vel 3 | none 3 | 169–5000 | st 11, und 11, sep 10, ur 4, emp 6 | 178–9000 | st 9, und 13, sep 11, ur 6, emp 9, noise 3 (kinds: transfer 1, point 2) | none 1, peaks 2 |
| banjo head | 4 | 0.61 | point 4 (0.93–1) | vel 4 | none 4 | 84–10000 | st 18, und 12, sep 19, ur 2, emp 29 | 89–18000 | st 24, und 13, sep 19, ur 2, emp 34 (kinds: point 4) | peaks 4 |
| cello-1 | 1 | 1.22 | point 1 (1–1) | vel 1 | none 1 | 169–10000 | st 4, und 4, sep 2, ur 1, emp 6 | 178–18000 | st 1, sep 4, ur 2, emp 8, noise 5 (kinds: transfer 1) | peaks 1 |
| cello-2 | 1 | 1.22 | point 1 (1–1) | vel 1 | none 1 | 169–10000 | st 4, und 1, sep 1, ur 4, emp 6, noise 1 | 178–18000 | sep 1, ur 4, emp 9, noise 6 (kinds: transfer 1) | peaks 1 |
| admittance | 1 | 0.61 | point 1 (1–1) | vel 1 | none 1 | 84–5000 | st 2, und 5, sep 2, ur 1, emp 7 | 89–9000 | und 2, sep 5, ur 1, emp 7, noise 5 (kinds: transfer 1) | peaks 1 |
| guitar | 1 | 1.22 | point 1 (1–1) | vel 1 | none 1 | 169–18000 | st 4, und 7, sep 1, ur 2, emp 3, noise 3 | 178–18000 | st 4, und 7, sep 1, ur 2, emp 3, noise 3 (kinds: point 1) | peaks 1 |
| ruler grid acc | 10 | 0.61 | transfer 9, point 1 (0.46–0.91) | acc 10 | none 10 | 84–5000 | st 5, und 12, sep 41, ur 8, emp 100, noise 4 | 89–9000 | st 12, und 25, sep 50, ur 8, emp 101, noise 4 (kinds: transfer 10) | peaks 10 |
| 4C6 6modes | 24 | 0.2 | transfer 24 (0.34–0.69) | acc 24 | impulse 24 | 28–4500 | st 9, und 7, sep 160, ur 47, emp 134, noise 171 | 28–4500 | st 9, und 7, sep 160, ur 47, emp 134, noise 171 (kinds: transfer 24) | file 23, peaks 1 |
| 4C6 modal fit | 20 | 0.2 | transfer 20 (0.16–0.69) | acc 20 | impulse 20 | 28–14400 | st 7, und 9, sep 157, ur 6, emp 258, noise 103 | 28–14400 | st 7, und 9, sep 157, ur 6, emp 258, noise 103 (kinds: transfer 20) | file 20 |

Range notes: beam ch0: constant fill from 5000 Hz.

## Table-top noise, 'undecided', hidden masses and an undecided kind

Counted over the analysis-range run of every line, then over the pooled bands. Table-top noise: a band that would be 'statistical' but whose variance reads a lower bound at the top of the tables (30) on a line with no time record and no usable coherence, now 'noise' (reason "noise, no modes, or a high overlap: ..."). Other noise: the time-record or coherence gate. 'undecided': a 'statistical' band whose 16–84 % m interval reaches below 0.5. Mass hidden: a band whose mass interval is wider than ×4 or open at an end.

| group | line-bands | table-top noise | other noise | statistical | undecided | mass shown | mass hidden |
|---|---|---|---|---|---|---|---|
| 4C6 | 1224 | 0 | 305 | 16 | 16 | 0 | 0 |
| 3C6 | 45 | 1 | 2 | 1 | 0 | 0 | 0 |
| beam | 72 | 0 | 0 | 2 | 8 | 0 | 0 |
| brake | 609 | 32 | 0 | 3 | 12 | 0 | 0 |
| instruments | 193 | 1 | 3 | 43 | 40 | 34 | 98 |
| ruler | 170 | 4 | 0 | 5 | 12 | 0 | 0 |
| all | 2313 | 38 | 310 | 70 | 88 | 34 | 98 |

The caution near the resolution limit (raw half-width under `HW_GEN` bins) is on 24 of the 158 line-bands with a variance m ('statistical' or 'undecided'); in the instrument files on 12 of 83.

Pooled bands:

| ensemble | bands | table-top noise | statistical | undecided | mass shown | mass hidden | lines kind undecided |
|---|---|---|---|---|---|---|---|
| 4C6 plate | 13 | 0 | 0 | 0 | 0 | 0 | 4/12 |
| brake pin H11 asym variation | 29 | 5 (501, 3981, 5012, 7943, 10000 Hz) | 0 | 0 | 0 | 0 | 2/5 |
| brake pin H11 sym variation | 29 | 1 (2512 Hz) | 0 | 0 | 0 | 0 | 0/5 |
| brake pin H12 mass | 29 | 1 (39811 Hz) | 2 | 0 | 0 | 0 | 0/4 |
| brake pin H22 sym mass variation | 29 | 0 | 0 | 1 | 0 | 0 | 0/4 |
| 4C6 6modes | 22 | 0 | 0 | 0 | 0 | 0 | 4/24 |
| 4C6 modal fit | 27 | 0 | 0 | 0 | 0 | 0 | 4/20 |

Lines with `kind_undecided` (read as transfer with a point fraction of at least 0.6 or at most 0.4): 21 of 104: 3C6 p2 noise 2s line 0.72; 3C6 p2 noise 30s line 0.70; 3C6 p3 impulse line 0.24; 4C6 plate line 0 0.62; 4C6 plate line 1 0.70; 4C6 plate line 4 0.68; 4C6 plate line 5 0.78; beam ch2 0.87; brake disc 2x2 ch0 0.37; brake disc 2x2 ch2 0.80; brake pin H11 asym variation ch3 0.60; brake pin H11 asym variation ch4 0.62; ruler grid acc ch4 0.60; 4C6 6modes line 11 0.35; 4C6 6modes line 13 0.69; 4C6 6modes line 17 0.69; 4C6 6modes line 21 0.34; 4C6 modal fit line 0 0.16; 4C6 modal fit line 4 0.40; 4C6 modal fit line 5 0.69; 4C6 modal fit line 7 0.61.

## Synthetic acceptance (Task 11, quoted)

<!-- hand:synthetic -->
Quoted from the Task 11 acceptance run as of round 2 (2026-12-06, after R67–R75),
`tests/test_overlap_acceptance.py`: 30 seeds per case, one synthetic band at 3150 Hz,
GOE ('wl') spacing and Gaussian mode shapes (α = 3) unless the row says otherwise.
Columns: bins per half-power width; regimes over the 30 seeds; η median over finite
seeds (N; σ distance from the nearer limit); the seed count: for m_true ≥ 0.5 the
seeds with a variance m, 'statistical' + 'undecided', against the 10 required (R74),
for the low-m rows the 'statistical' seeds against fewer than 15; coverage of m_true
by the 16–84 % interval in the seeds with a variance m; m_reim/m_var interval overlap;
m median over those seeds.

| # | m | R | bins | kind | spacing | shapes/α | regimes | η med (N; σ) | seed count | coverage | overlap | m med | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.3 | 10 | 12 | point | wl | gauss/3 | sep 16, emp 13, und 1 | 0.952 (17; +0.7σ) | st 0 < 15 (−5.5σ) | none | 1/1 | 2.516 | pass / pass / — / pass |
| 2 | 1 | 10 | 12 | point | wl | gauss/3 | und 14, sep 12, st 2, emp 1, ur 1 | 1.041 (29; +1.7σ) | 2 + 14 = 16 ≥ 10 | 16/16 = 1.00 (+4.0σ) | 16/16 | 1.170 | pass ×4 |
| 3 | 3 | 10 | 12 | point | wl | gauss/3 | und 17, st 8, sep 3, emp 1, ur 1 | 1.081 (29; +0.9σ) | 8 + 17 = 25 ≥ 10 | 22/25 = 0.88 (+3.8σ) | 25/25 | 1.116 | pass ×4 |
| 4 | 10 | 10 | 12 | point | wl | gauss/3 | und 17, st 8, sep 3, ur 1, emp 1 | 1.191 (29; −0.2σ) | 8 + 17 = 25 ≥ 10 | 22/25 = 0.88 (+3.8σ) | 25/25 | 0.774 | **xfail (non-strict)** / pass / pass / pass |
| 5 | 0.3 | 100 | 6 | point | wl | gauss/3 | sep 29, emp 1 | 0.996 (29; +3.9σ) | st 0 < 15 (−5.5σ) | none | skip | — | pass / pass / — / skip |
| 6 | 1 | 100 | 6 | point | wl | gauss/3 | st 23, und 5, sep 1, ur 1 | 1.037 (30; +1.8σ) | 23 + 5 = 28 ≥ 10 | 14/28 = 0.50 (+0.0σ) | 28/28 | 1.063 | pass ×4 |
| 7 | 3 | 100 | 6 | point | wl | gauss/3 | st 30 | 0.950 (30; +4.0σ) | 30 + 0 = 30 ≥ 10 | 22/30 = 0.73 (+2.6σ) | 30/30 | 0.976 | pass ×4 |
| 8 | 10 | 100 | 6 | point | wl | gauss/3 | st 29, ur 1 | 1.014 (30; +1.5σ) | 29 + 0 = 29 ≥ 10 | 20/29 = 0.69 (+2.0σ) | 29/29 | 0.975 | pass ×4 |
| 9 | 0.3 | 1000 | 6 | point | wl | gauss/3 | sep 30 | 1.046 (30; +4.0σ) | st 0 < 15 (−5.5σ) | none | skip | — | pass / pass / — / skip |
| 10 | 1 | 1000 | 6 | point | wl | gauss/3 | st 16, sep 14 | 0.998 (30; +4.7σ) | 16 + 0 = 16 ≥ 10 | 10/16 = 0.62 (+1.0σ) | 16/16 | 0.987 | pass ×4 |
| 11 | 1 | 100 | 6 | point | random | gauss/3 | st 27, und 3 | 1.043 (30; +0.7σ) | 27 + 3 = 30 ≥ 10 | 22/30 = 0.73 (+2.6σ) | 30/30 | 0.975 | pass ×4 |
| 12 | 1 | 100 | 6 | point | even | gauss/3 | st 27, und 2, ur 1 | 0.932 (30; +2.6σ) | 27 + 2 = 29 ≥ 10 | 21/29 = 0.72 (+2.4σ) | 29/29 | 1.069 | pass ×4 |
| 13 | 1 | 100 | 6 | point | wl | sin/2.25 | st 24, und 4, ur 2 | 0.864 (30; +0.0σ) | 24 + 4 = 28 ≥ 10 | 21/28 = 0.75 (+2.6σ) | 28/28 | 0.926 | pass ×4 |
| 14 | 3 | 100 | 6 | point | wl | sin/2.25 | st 29, ur 1 | 0.918 (30; +2.2σ) | 29 + 0 = 29 ≥ 10 | 23/29 = 0.79 (+3.2σ) | 29/29 | 1.023 | pass ×4 |
| 15 | 10 | 100 | 6 | point | wl | sin/2.25 | st 29, ur 1 | 1.010 (30; +1.8σ) | 29 + 0 = 29 ≥ 10 | 21/29 = 0.72 (+2.4σ) | 29/29 | 1.148 | pass ×4 |
| 16 | 0.3 | 10 | 12 | transfer | wl | gauss/3 | emp 12, sep 11, und 4, ur 2, noise 1 | 0.842 (17; −0.2σ) | st 0 < 15 (−5.5σ) | none | n/a | 2.253 | **xfail (non-strict)** / pass / — / — |
| 17 | 1 | 10 | 12 | transfer | wl | gauss/3 | und 13, sep 13, ur 2, st 1, emp 1 | 0.864 (29; +0.6σ) | 1 + 13 = 14 ≥ 10 | 14/14 = 1.00 (+3.7σ) | n/a | 0.756 | pass ×3 / — |
| 18 | 3 | 10 | 12 | transfer | wl | gauss/3 | und 15, sep 10, noise 3, st 1, ur 1 | 0.906 (27; +1.0σ) | 1 + 15 = 16 ≥ 10 | 16/16 = 1.00 (+4.0σ) | n/a | 0.222 | pass ×3 / — |
| 19 | 0.3 | 100 | 6 | transfer | wl | gauss/3 | sep 16, und 12, st 2 | 1.004 (30; +3.3σ) | st 2 < 15 (−4.7σ) | none | n/a | 2.320 | pass / pass / — / — |
| 20 | 1 | 100 | 6 | transfer | wl | gauss/3 | st 15, und 13, sep 2 | 1.018 (30; +0.7σ) | 15 + 13 = 28 ≥ 10 | 20/28 = 0.71 (+2.3σ) | n/a | 1.181 | pass ×3 / — |
| 21 | 3 | 100 | 6 | transfer | wl | gauss/3 | st 23, und 6, ur 1 | 1.025 (30; +1.8σ) | 23 + 6 = 29 ≥ 10 | 20/29 = 0.69 (+2.0σ) | n/a | 0.630 | pass ×3 / — |
| 22 | 3 | 10 | 6 | point | wl | gauss/3 | ur 25, sep 3, emp 1, und 1 | 0.316 (29; −3.9σ) | ur 25 > 15 | — | 1/1 | 0.359 | pass (limit test only) |

Row 22 is the resolution limit: its η is the raw width of 'under-resolved' bands and is not tested. For the low-m rows (1, 5, 9, 16, 19) the test is that the band does NOT read 'statistical'; their m median is over their few seeds with a variance m. Round 2 moved labels, not values: at R = 10 most seeds with a variance m are now 'undecided' (rows 2–4, 17, 18: 1–8 'statistical' of 14–25), because their intervals reach 0; at R = 100 a few are (rows 6, 11–13, 19–21). The table-top rule (R67) moved 1 seed of row 16 and 3 of row 18 to 'noise' (each read m = 30 with no noise reference): row 16's η median then misses by −0.2σ (R75), and row 18's coverage and η median move to 16/16 and 0.906 over 27 seeds (were 18/19 and 0.889 over 30).

Pooled coverage of m_true by the 16–84 % interval (target 0.70):

| Pool | Cases | Covered / N | Fraction | σ from 0.70 |
|---|---|---|---|---|
| point (matching, m_true ≥ 0.5) | 9 | 169 / 228 | 0.741 | +1.4σ |
| transfer (matching, m_true ≥ 0.5) | 4 | 70 / 87 | 0.805 | +2.1σ |
| sin, α = 2.25 | 3 | 65 / 86 | 0.756 | +1.1σ |

What the table does not show by itself, all from the same run:

- **Two η xfails (non-strict):** η median at point m = 10, R = 10, 12 bins reads 1.191 at 30 seeds (−0.2σ from the limit); over 200 seeds it reads 1.076, inside the limit. Over those 200 seeds 163 were 'statistical' before round 2 (η 1.066) and the 36 others read about 2.1×. Added in round 2 (R75): row 16, transfer m = 0.3, R = 10, reads 0.842 over 17 seeds (−0.2σ), 0.877 over 126 of 200 seeds; seed 16 read m = 30 at m_true 0.30, R67 moved it to 'noise', and its η (1.21×) left the median, which read 0.901 over 18 before.
- **Passes with no margin:** row 6's gross coverage is exactly 14/28 = 0.50 (+0.0σ; 0.62 over 200 seeds); row 13 passes its η criterion at +0.0σ. One seed on another BLAS could flip either. (Row 19, 14 'statistical' seeds against fewer than 15 before round 2, now has 2.)
- **Transfer m reads low, so the transfer headline is a lower bound:** m med 0.222 at m = 3, R = 10 over the 16 seeds with a variance m (0.254 over 19 before round 2, three seeds at the table top now being 'noise'; 0.289 over 200 seeds then) and 0.630 at m = 3, R = 100, i.e. 0.22–0.63× at m = 3. The transfer statistic loses sensitivity by m ≈ 3. Coverage stays high because the intervals are wide or open lower bounds.
- **R = 1000 is at the tables' edge:** at m = 1, R = 1000 (row 10) 14 of 30 seeds leave the tables and fall back to 'separate'.
- **Route 3 cannot be told apart from route 2 on matching data:** m_reim and m_var agree to about 1 % with intervals of about ±25 %, so their overlap is 100 % in every point case.
- **sin·sin shapes (α = 2.25) at m = 10 read m high:** 1.148 at 30 seeds (row 15), 1.226–1.231 over 200 seeds, with coverage 0.65–0.66. The tables are Gaussian-shape tables.
- **The η median at R = 10 rests on two opposite biases cancelling:** 'statistical' seeds read low (transfer m = 1: 0.837 over 200 seeds), the 'separate' and 'under-resolved' seeds about 2× high.
- **Added after the final review (R56): the near-limit case**, point m = 3, R = 30, 6 bins per width, 30 seeds. 14 seeds carry a variance m (12 'statistical', 2 'undecided' since round 2), at a median η/η_true of 1.456, with raw half-widths 3.0–6.11 bins. 13 of the 14 carry the new caution (raw half-width under `HW_GEN` = 6 bins); seed 5 reads 6.11 bins and η 3.06× and carries none. The criterion "every 'statistical' or 'undecided' seed carries the caution" is a non-strict xfail with that reason; a passing test pins the rule (the caution appears exactly when the raw half-width is under 6 bins). See finding 18.
<!-- /hand:synthetic -->

## Reference A: η against fitted 2ζ

Bands holding fitted modes, every line. The fitted 2ζ is the mean over the band's fitted modes (`eta_fit`). Fits come from the two files that carry a ModalData ("file") or from fitting every counted peak of the 'separate' and 'under-resolved' bands ("peaks", see the method above). Ratio = η/2ζ: median (16–84 %).

**Only the "file" fits are independent of the estimator.** The "peaks" fits are partly circular: the peaks fitted are the estimator's own counted peaks; each window is fp ± 5·w, w being its correlation half-width; the width check rejects a fit whose half-power half-width exceeds half that window; and only the bands it calls 'separate' or 'under-resolved' get fits, so a band it wrongly reads as 'statistical' or 'undecided' cannot appear here as a miss. The two sources are given apart first; the tables after them pool both.

Peak fits: 274 kept; rejected 1163 for |phase| ≥ 30°, 47 for ζ outside (0, 0.5), 309 with fn at the window edge, 196 with the half-power half-width ζ·fn over half the window, 97 with a relative residual over 0.3, 0 failed.

Fit type: the type the fits support, by the median |phase| of the strongest 8 candidate peaks fitted as 'acc' and as 'vel', against the type `measurement_type='auto'` resolved to:

| label | lines | auto type | fit type | median |phase| as acc / as vel (°) |
|---|---|---|---|---|
| 3C6 p2 noise 2s | 1 | acc 1 | vel 1 | 69 / 20 |
| 3C6 p2 noise 30s | 1 | acc 1 | vel 1 | 71 / 20 |
| 4C6 plate | 11 | acc 11 | acc 11 | 22 / 52 |
| beam | 3 | acc 3 | acc 3 | 3 / 77 |
| brake disc 2x2 | 3 | acc 3 | vel 3 | 82 / 14 |
| brake pin H11 asym variation | 5 | acc 5 | vel 2, acc 3 | 31 / 30 |
| brake pin H11 sym variation | 5 | acc 5 | vel 5 | 34 / 9 |
| brake pin H12 mass | 4 | acc 4 | vel 3, acc 1 | 62 / 30 |
| brake pin H22 sym mass variation | 1 | vel 1 | acc 1 | 32 / 50 |
| keyboard admittance | 3 | vel 3 | vel 3 | 75 / 15 |
| banjo head | 4 | vel 4 | vel 4 | 56 / 13 |
| cello-1 | 1 | vel 1 | vel 1 | 60 / 24 |
| cello-2 | 1 | vel 1 | vel 1 | 75 / 13 |
| admittance | 1 | vel 1 | vel 1 | 66 / 20 |
| guitar | 1 | vel 1 | vel 1 | 62 / 12 |
| ruler grid acc | 10 | acc 10 | acc 9, vel 1 | 18 / 57 |
| 4C6 6modes | 1 | acc 1 | acc 1 | 56 / 57 |

By fit source ("file": the files' own fits, independent; "peaks": seeded by the estimator, partly circular):

| fit source | groups | regime | bands | ratio η/2ζ | within 1.5× | within 2× |
|---|---|---|---|---|---|---|
| file | 4C6 32 | separate | 32 | 1.14 (0.96–1.94) | 21/32 (66 %) | 27/32 (84 %) |
| file | 4C6 34 | under-resolved | 34 | 0.82 (0.52–0.94) | 20/34 (59 %) | 31/34 (91 %) |
| peaks | 3C6 1, 4C6 3, beam 5, brake 33, instruments 13, ruler 5 | separate | 60 | 0.93 (0.57–1.27) | 42/60 (70 %) | 54/60 (90 %) |
| peaks | brake 2, instruments 2, ruler 1 | under-resolved | 5 | 0.72 (0.42–0.81) | 3/5 (60 %) | 3/5 (60 %) |

Both sources pooled, by group:

| group | regime | bands | ratio η/2ζ | within 1.5× | within 2× |
|---|---|---|---|---|---|
| 4C6 | separate | 35 | 1.12 (0.95–1.94) | 24/35 (69 %) | 30/35 (86 %) |
| 4C6 | under-resolved | 34 | 0.82 (0.52–0.94) | 20/34 (59 %) | 31/34 (91 %) |
| 3C6 | separate | 1 | 0.94 (0.94–0.94) | 1/1 (100 %) | 1/1 (100 %) |
| beam | separate | 5 | 0.87 (0.86–1.05) | 5/5 (100 %) | 5/5 (100 %) |
| brake | separate | 33 | 1.00 (0.55–1.22) | 21/33 (64 %) | 29/33 (88 %) |
| brake | under-resolved | 2 | 0.68 (0.54–0.81) | 1/2 (50 %) | 1/2 (50 %) |
| instruments | separate | 13 | 0.75 (0.56–1.41) | 8/13 (62 %) | 11/13 (85 %) |
| instruments | under-resolved | 2 | 0.54 (0.39–0.70) | 1/2 (50 %) | 1/2 (50 %) |
| ruler | separate | 5 | 1.05 (0.65–1.43) | 4/5 (80 %) | 5/5 (100 %) |
| ruler | under-resolved | 1 | 0.72 (0.72–0.72) | 1/1 (100 %) | 1/1 (100 %) |
| all | separate | 92 | 1.02 (0.65–1.42) | 63/92 (68 %) | 81/92 (88 %) |
| all | under-resolved | 39 | 0.77 (0.51–0.90) | 23/39 (59 %) | 34/39 (87 %) |

By the fitted half-power width in bins (2ζ·f_c/Δf), all groups, one row per regime in which η was reported (the ratio is over that row's bands only):

| fitted width (bins) | regime | bands | fit source | ratio η/2ζ | within 1.5× |
|---|---|---|---|---|---|
| 1.5–3 | under-resolved | 25 | peaks 2, file 23 | 0.85 (0.68–0.96) | 21/25 (84 %) |
| 3–6 | under-resolved | 13 | peaks 2, file 11 | 0.54 (0.50–0.62) | 2/13 (15 %) |
| 3–6 | separate | 14 | peaks 2, file 12 | 0.98 (0.89–1.07) | 13/14 (93 %) |
| 6–9 | under-resolved | 1 | peaks 1 | 0.31 (0.31–0.31) | 0/1 (0 %) |
| 6–9 | separate | 4 | peaks 4 | 1.21 (1.04–1.34) | 4/4 (100 %) |
| 9–20 | separate | 45 | peaks 25, file 20 | 1.18 (0.93–1.92) | 31/45 (69 %) |
| 20–∞ | separate | 29 | peaks 29 | 0.69 (0.50–1.06) | 15/29 (52 %) |

'Statistical' and 'undecided' bands get no peak fits (the brief fits 'separate' and 'under-resolved' bands only), so their η is checked against the band decay (route 5, trusted bands only), which is independent of the correlation width:

| group | regime | bands | ratio η/η_decay | within 1.5× | within 2× |
|---|---|---|---|---|---|
| 4C6 | statistical | 6 | 2.10 (1.29–5.20) | 3/6 (50 %) | 3/6 (50 %) |
| 4C6 | undecided | 10 | 1.51 (1.14–1.86) | 4/10 (40 %) | 8/10 (80 %) |
| 4C6 | statistical or undecided | 16 | 1.51 (1.25–3.45) | 7/16 (44 %) | 11/16 (69 %) |
| 4C6 | separate | 260 | 1.37 (1.13–2.53) | 168/260 (65 %) | 210/260 (81 %) |
| 3C6 | statistical | 1 | 0.56 (0.56–0.56) | 0/1 (0 %) | 1/1 (100 %) |
| 3C6 | statistical or undecided | 1 | 0.56 (0.56–0.56) | 0/1 (0 %) | 1/1 (100 %) |
| 3C6 | separate | 5 | 1.10 (1.06–1.22) | 5/5 (100 %) | 5/5 (100 %) |
| beam | separate | 7 | 1.21 (1.05–1.35) | 7/7 (100 %) | 7/7 (100 %) |
| brake | separate | 41 | 1.18 (1.12–1.64) | 31/41 (76 %) | 35/41 (85 %) |
| instruments | statistical | 30 | 1.35 (0.95–2.84) | 17/30 (57 %) | 23/30 (77 %) |
| instruments | undecided | 33 | 2.13 (1.17–5.91) | 11/33 (33 %) | 15/33 (45 %) |
| instruments | statistical or undecided | 63 | 1.70 (1.03–4.38) | 28/63 (44 %) | 38/63 (60 %) |
| instruments | separate | 22 | 1.66 (1.13–4.63) | 10/22 (45 %) | 13/22 (59 %) |
| ruler | statistical | 1 | 4.94 (4.94–4.94) | 0/1 (0 %) | 0/1 (0 %) |
| ruler | undecided | 8 | 2.00 (1.61–4.93) | 1/8 (12 %) | 4/8 (50 %) |
| ruler | statistical or undecided | 9 | 2.11 (1.63–4.97) | 1/9 (11 %) | 4/9 (44 %) |
| ruler | separate | 31 | 1.70 (1.04–4.01) | 9/31 (29 %) | 20/31 (65 %) |
| all | statistical | 38 | 1.37 (0.95–3.67) | 20/38 (53 %) | 27/38 (71 %) |
| all | undecided | 51 | 1.93 (1.19–5.78) | 16/51 (31 %) | 27/51 (53 %) |
| all | statistical or undecided | 89 | 1.70 (1.04–4.92) | 36/89 (40 %) | 54/89 (61 %) |
| all | separate | 366 | 1.35 (1.12–2.56) | 230/366 (63 %) | 290/366 (79 %) |

Band decay (route 5, trusted bands) against the same fits: η_decay/2ζ 0.74 (0.44–0.94) over 119 bands, 71/119 (60 %) within 1.5×.

![Reference A](overlap/figures/overlap-reference-a.png)

## Reference B: each line against pooled, and the ensemble check

For each ensemble file: per band, the pooled regime and m (16–84 % interval; ≥ a lower bound), the lines' own m (median and 16–84 % over the lines with an m), how many lines carry a variance m ('statistical' or 'undecided'), and the ensemble ratio: the across-line relative variance at fixed frequency, band-averaged (Re Y for a point FRF, |Y|² for a transfer FRF, variance over lines with ddof = 1), over the median of the lines' along-frequency r. Ergodicity, which the method rests on, predicts a ratio near 1. "k ≥" after the lines' m: k of those lines give m only as a lower bound (one line reads a lower bound when its r lies at or below the 84th-percentile curve's floor, and its m is then the 16th-percentile crossing); a pooled m of at least 3 lines is judged against the median curve's floor instead, so a pooled m above the lines' bounds does not contradict them.

### 4C6 plate (12 lines, transfer)

Pooled regimes: sep 2, emp 9, noise 2.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 63 | empty | – | – | 0/12 | – | – | 23 |
| 79 | empty | – | – | 0/12 | – | – | 19 |
| 100 | empty | – | 0.97 (0.97–0.97), 1 ≥ | 0/12 | – | 0.056 | 7.2 |
| 126 | noise | – | – | 0/12 | – | – | 8.8 |
| 158 | noise | – | – | 0/12 | – | – | 0.18 |
| 200 | empty | – | – | 0/12 | – | – | 6.4 |
| 251 | empty | – | – | 0/12 | – | – | 1.3 |
| 316 | empty | – | – | 0/12 | – | – | 2.6 |
| 398 | empty | – | – | 0/12 | – | – | 0.81 |
| 501 | empty | – | 0.72 (0.72–0.72), 1 ≥ | 0/12 | – | 0.083 | 1.5 |
| 631 | separate | 0.078 [0.047, 0.12] | 0.076 (0.063–0.098) | 0/12 | 0.0083 | 0.0082 | 0.95 |
| 794 | separate | 0.16 [0.11, 0.22] | 0.1 (0.071–0.17) | 0/12 | 0.0049 | 0.0041 | 1.3e+02 |
| 1000 | empty | – | – | 0/12 | – | – | 4.9 |

### brake pin H11 asym variation (5 lines, transfer)

Pooled regimes: sep 1, ur 1, emp 22, noise 5.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 63 | empty | – | – | 0/5 | – | – | 1.3 |
| 79 | empty | – | – | 0/5 | – | – | 1.3 |
| 100 | under-resolved | 0.12 [–, –] | 0.19 (0.14–0.26) | 0/5 | 0.0027 | 0.0043 | 2.1 |
| 126 | empty | – | 0.17 (0.15–0.2) | 0/5 | – | 0.0034 | 4.4 |
| 158 | empty | – | – | 0/5 | – | – | 9.2 |
| 200 | empty | – | – | 0/5 | – | – | 1.6 |
| 251 | empty | – | – | 0/5 | – | – | 1.4 |
| 316 | empty | – | – | 0/5 | – | – | 1.6 |
| 398 | empty | – | – | 0/5 | – | – | 2.6 |
| 501 | noise | – | – | 0/5 | – | – | 4.5 |
| 631 | empty | – | – | 0/5 | – | – | 2.4 |
| 794 | empty | – | – | 0/5 | – | – | 0.0089 |
| 1000 | empty | – | 0.042 (0.042–0.042) | 0/5 | – | 0.0048 | 0.29 |
| 1259 | empty | – | – | 0/5 | – | – | 0.79 |
| 1585 | empty | – | – | 0/5 | – | – | 2.7 |
| 1995 | empty | – | – | 0/5 | – | – | 1.7 |
| 2512 | empty | – | – | 0/5 | – | – | 0.5 |
| 3162 | empty | – | – | 0/5 | – | – | 0.16 |
| 3981 | noise | – | – | 0/5 | – | – | 1.8 |
| 5012 | noise | – | – | 0/5 | – | – | 2 |
| 6310 | empty | – | – | 0/5 | – | – | 5.2 |
| 7943 | noise | – | – | 0/5 | – | – | 7.3 |
| 10000 | noise | – | – | 0/5 | – | – | 11 |
| 12589 | empty | – | – | 0/5 | – | – | 18 |
| 15849 | empty | – | – | 0/5 | – | – | 3.1 |
| 19953 | empty | – | 0.22 (0.22–0.22) | 0/5 | – | 0.025 | 4.4 |
| 25119 | empty | – | 0.43 (0.43–0.43) | 0/5 | – | 0.02 | 0.97 |
| 31623 | empty | – | – | 0/5 | – | – | 0.41 |
| 39811 | separate | 0.22 [0.1, 0.52] | 0.21 (0.21–0.57), 1 ≥ | 0/5 | 0.023 | 0.024 | 0.97 |

### brake pin H11 sym variation (5 lines, transfer)

Pooled regimes: sep 2, ur 2, emp 24, noise 1.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 63 | empty | – | – | 0/5 | – | – | 1.3 |
| 79 | empty | – | – | 0/5 | – | – | 1.7 |
| 100 | empty | – | 0.12 (0.093–0.15) | 0/5 | – | 0.0037 | 6.5 |
| 126 | under-resolved | 0.18 [–, –] | 0.18 (0.15–0.43), 1 ≥ | 0/5 | 0.0039 | 0.0034 | 5.8 |
| 158 | empty | – | 0.28 (0.28–0.28) | 0/5 | – | 0.0042 | 2.8 |
| 200 | empty | – | – | 0/5 | – | – | 4.9 |
| 251 | empty | – | 0.18 (0.18–0.18) | 0/5 | – | 0.0012 | 2.2 |
| 316 | empty | – | – | 0/5 | – | – | 2.3 |
| 398 | under-resolved | 0.42 [–, –] | 0.36 (0.35–0.38) | 0/5 | 0.0026 | 0.0021 | 3.6 |
| 501 | empty | – | – | 0/5 | – | – | 3.2 |
| 631 | empty | – | – | 0/5 | – | – | 3.6 |
| 794 | empty | – | – | 0/5 | – | – | 4 |
| 1000 | empty | – | – | 0/5 | – | – | 0.12 |
| 1259 | empty | – | 0.12 (0.12–0.12) | 0/5 | – | 0.014 | 0.59 |
| 1585 | empty | – | – | 0/5 | – | – | 0.041 |
| 1995 | empty | – | – | 0/5 | – | – | 2.8 |
| 2512 | noise | – | – | 0/5 | – | – | 3.7 |
| 3162 | empty | – | – | 0/5 | – | – | 7 |
| 3981 | empty | – | – | 0/5 | – | – | 6.8 |
| 5012 | empty | – | – | 0/5 | – | – | 5.4 |
| 6310 | empty | – | – | 0/5 | – | – | 21 |
| 7943 | empty | – | – | 0/5 | – | – | 52 |
| 10000 | empty | – | – | 0/5 | – | – | 86 |
| 12589 | empty | – | – | 0/5 | – | – | 58 |
| 15849 | empty | – | – | 0/5 | – | – | 8.1 |
| 19953 | separate | 0.14 [0.059, 0.33] | 0.16 (0.15–0.18) | 0/5 | 0.021 | 0.018 | 1.9 |
| 25119 | separate | 0.15 [0.073, 0.29] | 0.14 (0.11–0.27) | 0/5 | 0.014 | 0.012 | 2.5 |
| 31623 | empty | – | – | 0/5 | – | – | 2 |
| 39811 | empty | – | 0.57 (0.57–0.57) | 1/5 | – | 0.017 | 14 |

### brake pin H12 mass (4 lines, transfer)

Pooled regimes: st 2, sep 2, emp 24, noise 1.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 63 | empty | – | – | 0/4 | – | – | 1.3 |
| 79 | empty | – | – | 0/4 | – | – | 3.7 |
| 100 | empty | – | – | 0/4 | – | – | 1.5 |
| 126 | empty | – | – | 0/4 | – | – | 1.1 |
| 158 | empty | – | – | 0/4 | – | – | 1 |
| 200 | empty | – | – | 0/4 | – | – | 0.64 |
| 251 | empty | – | 0.25 (0.25–0.25) | 0/4 | – | 0.0017 | 0.35 |
| 316 | empty | – | – | 0/4 | – | – | 1.1 |
| 398 | empty | – | 0.39 (0.39–0.39) | 0/4 | – | 0.0041 | 1.1e+02 |
| 501 | empty | – | – | 0/4 | – | – | 1 |
| 631 | empty | – | – | 0/4 | – | – | 1.2 |
| 794 | empty | – | – | 0/4 | – | – | 1.1 |
| 1000 | empty | – | – | 0/4 | – | – | 1.2 |
| 1259 | separate | 0.24 [0.11, 0.49] | 0.25 (0.21–0.26), 1 ≥ | 0/4 | 0.024 | 0.025 | 1.7 |
| 1585 | separate | 0.34 [0.067, 0.68] | 0.16 (0.12–0.21) | 0/4 | 0.047 | 0.019 | 5 |
| 1995 | empty | – | – | 0/4 | – | – | 5.9 |
| 2512 | empty | – | – | 0/4 | – | – | 17 |
| 3162 | empty | – | – | 0/4 | – | – | 5.6 |
| 3981 | empty | – | – | 0/4 | – | – | 4.6 |
| 5012 | empty | – | – | 0/4 | – | – | 1.6 |
| 6310 | empty | – | – | 0/4 | – | – | 0.53 |
| 7943 | empty | – | 0.35 (0.35–0.35) | 0/4 | – | 0.00013 | 4.3 |
| 10000 | empty | – | – | 0/4 | – | – | 8.4 |
| 12589 | empty | – | – | 0/4 | – | – | 28 |
| 15849 | empty | – | – | 0/4 | – | – | 1.6 |
| 19953 | statistical | 2.9 [1.7, 3.6] | 0.73 (0.66–0.79), 4 ≥ | 4/4 | 0.027 | 0.022 | 0.064 |
| 25119 | statistical | 0.8 [0.64, 1] | 0.66 (0.46–0.83) | 3/4 | 0.02 | 0.019 | 0.17 |
| 31623 | empty | – | – | 0/4 | – | – | 0.54 |
| 39811 | noise | – | 4.1 (1.4–8.8), 4 ≥ | 4/4 | – | 0.018 | 0.16 |

### brake pin H22 sym mass variation (4 lines, point)

Pooled regimes: und 1, emp 28.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 63 | empty | – | – | 0/4 | – | – | 0.36 |
| 79 | empty | – | – | 0/4 | – | – | 0.9 |
| 100 | empty | – | – | 0/4 | – | – | 1.8 |
| 126 | empty | – | – | 0/4 | – | – | 0.45 |
| 158 | empty | – | – | 0/4 | – | – | 0.5 |
| 200 | empty | – | – | 0/4 | – | – | 0.65 |
| 251 | empty | – | – | 0/4 | – | – | 1.1 |
| 316 | empty | – | – | 0/4 | – | – | 1.7 |
| 398 | empty | – | 0.46 (0.46–0.46) | 0/4 | – | 0.0041 | 7.5 |
| 501 | empty | – | – | 0/4 | – | – | 0.99 |
| 631 | empty | – | – | 0/4 | – | – | 0.51 |
| 794 | empty | – | – | 0/4 | – | – | 0.88 |
| 1000 | empty | – | – | 0/4 | – | – | 6.7 |
| 1259 | empty | – | – | 0/4 | – | – | 4.8 |
| 1585 | empty | – | – | 0/4 | – | – | 5.4 |
| 1995 | empty | – | – | 0/4 | – | – | 0.34 |
| 2512 | empty | – | – | 0/4 | – | – | 6 |
| 3162 | empty | – | 11 (11–11) | 1/4 | – | 0.0014 | 4.4 |
| 3981 | empty | – | – | 0/4 | – | – | 7.1 |
| 5012 | empty | – | – | 0/4 | – | – | 5.3 |
| 6310 | empty | – | – | 0/4 | – | – | 1 |
| 7943 | empty | – | – | 0/4 | – | – | 1.3 |
| 10000 | empty | – | – | 0/4 | – | – | 12 |
| 12589 | empty | – | – | 0/4 | – | – | 8.5 |
| 15849 | empty | – | – | 0/4 | – | – | 62 |
| 19953 | empty | – | – | 0/4 | – | – | 0.38 |
| 25119 | empty | – | – | 0/4 | – | – | 0.74 |
| 31623 | empty | – | – | 0/4 | – | – | 3.3 |
| 39811 | undecided | 0.65 [0.43, 0.74] | 0.6 (0.31–0.64) | 2/4 | 0.026 | 0.026 | 0.15 |

### 4C6 6modes (24 lines, transfer)

Pooled regimes: sep 8, ur 1, emp 6, noise 7.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 32 | noise | – | – | 0/24 | – | – | 1.1 |
| 40 | noise | – | – | 0/24 | – | – | 0.81 |
| 50 | noise | – | – | 0/24 | – | – | 62 |
| 63 | noise | – | – | 0/24 | – | – | 16 |
| 79 | noise | – | – | 0/24 | – | – | 0.65 |
| 100 | noise | – | – | 0/24 | – | – | 0.56 |
| 126 | noise | – | – | 0/24 | – | – | 7.8 |
| 158 | empty | – | 0.52 (0.19–4.6), 2 ≥ | 1/24 | – | 0.009 | 14 |
| 200 | empty | – | 15 (0.03–30), 2 ≥ | 2/24 | – | 0.0042 | 2.6 |
| 251 | empty | – | 0.059 (0.032–0.1) | 0/24 | – | 0.0022 | 6.4 |
| 316 | empty | – | 30 (9.6–30), 2 ≥ | 2/24 | – | 0.012 | 38 |
| 398 | empty | – | 0.63 (0.32–1.1), 3 ≥ | 1/24 | – | 0.033 | 1.8 |
| 501 | under-resolved | 0.011 [–, –] | 0.0066 (0.0053–0.019) | 0/24 | 0.00065 | 0.00065 | 1.3 |
| 631 | empty | – | – | 0/24 | – | – | 0.53 |
| 794 | separate | 0.038 [0.032, 0.044] | 0.024 (0.011–0.059) | 0/24 | 0.00099 | 0.001 | 2.2 |
| 1000 | separate | 0.12 [0.11, 0.14] | 0.12 (0.092–0.14) | 1/24 | 0.001 | 0.0011 | 5.4 |
| 1259 | separate | 0.22 [0.16, 0.28] | 0.091 (0.061–0.63), 2 ≥ | 4/24 | 0.0047 | 0.0012 | 23 |
| 1585 | separate | 0.038 [0.032, 0.045] | 0.034 (0.018–0.056) | 0/24 | 0.0014 | 0.0014 | 2.2 |
| 1995 | separate | 0.044 [0.037, 0.051] | 0.037 (0.02–0.064) | 0/24 | 0.0012 | 0.001 | 2.3 |
| 2512 | separate | 0.17 [0.12, 0.25] | 0.13 (0.074–0.28), 1 ≥ | 2/24 | 0.01 | 0.0063 | 8.5 |
| 3162 | separate | 0.069 [0.049, 0.09] | 0.06 (0.036–0.14) | 0/24 | 0.0046 | 0.0043 | 16 |
| 3981 | separate | 0.1 [0.075, 0.14] | 0.11 (0.068–0.28) | 3/24 | 0.0045 | 0.0033 | 14 |

### 4C6 modal fit (20 lines, transfer)

Pooled regimes: sep 8, emp 13, noise 6.

| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | lines st or und | pooled η | lines η, median | ratio across/along |
|---|---|---|---|---|---|---|---|
| 32 | empty | – | 0.25 (0.25–0.25) | 0/20 | – | 0.014 | 8.6e+02 |
| 40 | empty | – | 0.059 (0.059–0.059) | 0/20 | – | 0.0068 | 1.2e+03 |
| 50 | empty | – | 0.1 (0.088–0.51), 1 ≥ | 0/20 | – | 0.012 | 3.4e+02 |
| 63 | empty | – | 15 (4.9–25), 1 ≥ | 1/20 | – | 0.026 | 2.5e+02 |
| 79 | noise | – | – | 0/20 | – | – | 1.2 |
| 100 | empty | – | 15 (4.8–25), 1 ≥ | 1/20 | – | 0.016 | 3.5e+02 |
| 126 | empty | – | – | 0/20 | – | – | 39 |
| 158 | empty | – | – | 0/20 | – | – | 5.7 |
| 200 | empty | – | – | 0/20 | – | – | 4.1 |
| 251 | separate | 0.057 [0.038, 0.079] | 0.055 (0.046–0.096) | 2/20 | 0.006 | 0.0061 | 2.9 |
| 316 | empty | – | 15 (5.2–25), 2 ≥ | 1/20 | – | 0.034 | 1.3e+02 |
| 398 | empty | – | 30 (30–30), 1 ≥ | 1/20 | – | 0.03 | 95 |
| 501 | separate | 0.082 [0.053, 0.12] | 0.078 (0.053–0.12) | 0/20 | 0.0084 | 0.009 | 9.8 |
| 631 | empty | – | – | 0/20 | – | – | 5 |
| 794 | separate | 0.083 [0.059, 0.11] | 0.083 (0.077–0.088) | 0/20 | 0.0048 | 0.0048 | 2 |
| 1000 | empty | – | – | 0/20 | – | – | 3.4 |
| 1259 | empty | – | – | 0/20 | – | – | 8.4 |
| 1585 | separate | 0.033 [0.026, 0.039] | 0.026 (0.022–0.045) | 0/20 | 0.0015 | 0.0016 | 4.8 |
| 1995 | separate | 0.091 [0.057, 0.13] | 0.094 (0.064–0.14) | 1/20 | 0.011 | 0.01 | 13 |
| 2512 | separate | 0.08 [0.061, 0.1] | 0.054 (0.04–0.2) | 2/20 | 0.0029 | 0.0016 | 7.6 |
| 3162 | separate | 0.11 [0.072, 0.17] | 0.074 (0.05–0.35), 3 ≥ | 2/20 | 0.0096 | 0.0057 | 5.4 |
| 3981 | separate | 0.083 [0.058, 0.11] | 0.087 (0.056–0.13) | 1/20 | 0.005 | 0.0037 | 2.2 |
| 5012 | noise | – | 0.063 (0.04–3.8), 1 ≥ | 1/20 | – | 0.0052 | 6.6 |
| 6310 | noise | – | 0.036 (0.02–0.37) | 1/20 | – | 0.0032 | 3.1 |
| 7943 | noise | – | 0.35 (0.093–0.57), 1 ≥ | 1/20 | – | 0.012 | 22 |
| 10000 | noise | – | 0.096 (0.071–0.24) | 0/20 | – | 0.0041 | 85 |
| 12589 | noise | – | 0.068 (0.05–0.4) | 1/20 | – | 0.0048 | 1.7e+03 |

Every pooled 'statistical' or 'undecided' band, with its ensemble ratio and pooled m:

| ensemble | band (Hz) | pooled regime | pooled m | ratio across/along |
|---|---|---|---|---|
| brake pin H12 mass | 19953 | statistical | 2.9 | 0.064 |
| brake pin H12 mass | 25119 | statistical | 0.8 | 0.17 |
| brake pin H22 sym mass variation | 39811 | undecided | 0.65 | 0.15 |

![ensemble ratio](overlap/figures/overlap-ensemble.png)

<!-- hand:reference-b -->
**Brake pin H12 mass set: pooled m against the lines' m.** The pooled and per-line values look far apart:

- At 19 953 Hz the pooled m is 2.9 [1.7, 3.6], against the lines' 0.73 (0.66–0.79).
- At 39 811 Hz the pooled m read ≥ 30, against the lines' 4.1 (1.4–8.8). Since round 2 (R67) the pooled band is 'noise': its reading is at the table top and none of the four lines has a time record or coherence. The reading stays in `m_var`; the discussion below is about it.

They do not contradict each other.

- **The lines give only lower bounds.** In both bands every one of the four lines gives m only as a lower bound ("4 ≥"). Each line's r lies at or below the floor of the 84th-percentile curve, so its m is the 16th-percentile crossing.
- **The pooled value is read against a different floor.** The pooled median r is judged against the median curve. At 19 953 Hz it crosses that curve at 2.9. At 39 811 Hz it lies on the curve's floor, so the pooled m is a lower bound at the grid's top, which R67 now reads as 'noise, no modes, or a high overlap'.

So the pooled value agrees with the lines' bounds, and adds an interval closed at both ends that no single line can give.

The one pooling issue it shows is the known one (finding 19, R41/R42). The bootstrap holds w and R fixed, here at a pooled η of 0.027 against the lines' median of 0.022. So the interval [1.7, 3.6] leaves out η's uncertainty and is narrower than it should be. It is not a new pooling finding.
<!-- /hand:reference-b -->

## Beam

- ch0: transfer (0.488), measured as acc, range 26–4762 Hz (constant fill from 5000 Hz): ur 1, emp 21.
- ch1: transfer (0.495), measured as acc, range 26–10000 Hz: st 1, und 4, sep 5, emp 15.
- ch2: transfer (0.872), measured as acc, range 26–10000 Hz: st 1, und 4, sep 3, ur 1, emp 16.

The independent mode list: every peak of 20·log10|H| with ≥ 10 dB prominence below 2500 Hz, fitted one at a time (`beam_modes` in the script). Per band, each column: regime: counted peaks (estimator) / modes in the list / mean spacing of the listed modes (Hz) / 1/n of the estimator's headline route (Hz).

| band (Hz) | ch0 | ch1 | ch2 |
|---|---|---|---|
| 32 | emp: 0 / 0 / – / – | emp: 0 / 0 / – / – | emp: – / 0 / – / – |
| 40 | emp: – / 0 / – / – | emp: – / 1 / – / – | emp: – / 1 / – / – |
| 50 | emp: 0 / 0 / – / – | emp: – / 0 / 37.8 / – | emp: – / 0 / 37.8 / – |
| 63 | emp: 0 / 0 / – / – | emp: 0 / 0 / – / – | emp: – / 0 / – / – |
| 79 | emp: – / 0 / – / – | emp: 1 / 1 / – / – | emp: – / 1 / – / – |
| 100 | emp: – / 0 / – / – | emp: – / 0 / 51.8 / – | emp: 0 / 0 / 51.8 / – |
| 126 | und: 22 / 0 / – / 1.32 | emp: 1 / 1 / – / – | emp: 1 / 1 / – / – |
| 158 | emp: – / 0 / – / – | emp: 0 / 0 / 66.2 / – | emp: 0 / 0 / 66.2 / – |
| 200 | emp: – / 0 / – / – | emp: 1 / 1 / – / – | emp: 1 / 1 / – / – |
| 251 | emp: – / 0 / – / – | emp: 1 / 1 / 78.5 / – | und: 2 / 1 / 78.5 / 29 |
| 316 | emp: – / 0 / – / – | emp: – / 0 / 90.9 / – | emp: 0 / 0 / 90.9 / – |
| 398 | emp: – / 0 / – / – | sep: 2 / 1 / 106 / 45.9 | emp: 1 / 1 / 106 / – |
| 501 | emp: – / 0 / – / – | emp: 1 / 1 / 119 / – | emp: 1 / 1 / 119 / – |
| 631 | emp: – / 0 / – / – | sep: 2 / 1 / 129 / 72.8 | emp: 1 / 1 / 129 / – |
| 794 | emp: – / 0 / – / – | sep: 2 / 2 / 151 / 91.7 | sep: 2 / 2 / 151 / 91.7 |
| 1000 | emp: – / 1 / – / – | emp: 1 / 1 / 171 / – | emp: 1 / 1 / 171 / – |
| 1259 | emp: – / 0 / – / – | emp: 1 / 1 / 288 / – | emp: 1 / 1 / 187 / – |
| 1585 | emp: – / 0 / – / – | emp: 1 / 1 / 217 / – | emp: 1 / 2 / 210 / – |
| 1995 | emp: – / 0 / – / – | sep: 2 / 2 / 248 / 230 | sep: 2 / 2 / 248 / 230 |
| 2512 | emp: – / 0 / – / – | sep: 3 / 1 / – / 193 | sep: 2 / 1 / – / 290 |
| 3162 | emp: – / 0 / – / – | und: 6 / 0 / – / 27.6 | und: 5 / 0 / – / 51 |
| 3981 | emp: – / 0 / – / – | und: 3 / 0 / – / 88.5 | sta: 2 / 0 / – / 35.6 |

A power law fitted to the 31 consecutive spacings of the listed modes (all lines): spacing ∝ f^0.53 (rms scatter 0.12 in ln spacing). A uniform Euler–Bernoulli beam in bending has spacing ∝ f^0.5 (n ∝ f^-0.5). This is the reference's trend, not the estimator's.

The estimator's own 1/n in its 'separate' bands, against the listed spacing in the same band:

| line | band (Hz) | counted peaks | band width B (Hz) | B / peaks (Hz) | estimator 1/n (Hz) | listed spacing (Hz) | ratio 1/n / listed |
|---|---|---|---|---|---|---|---|
| ch1 | 398 | 2 | 92 | 45.9 | 45.9 | 106 | 0.43 |
| ch1 | 631 | 2 | 146 | 72.8 | 72.8 | 129 | 0.56 |
| ch1 | 794 | 2 | 183 | 91.7 | 91.7 | 151 | 0.61 |
| ch2 | 794 | 2 | 183 | 91.7 | 91.7 | 151 | 0.61 |
| ch1 | 1995 | 2 | 460 | 230 | 230 | 248 | 0.93 |
| ch2 | 1995 | 2 | 460 | 230 | 230 | 248 | 0.93 |
| ch1 | 2512 | 3 | 580 | 193 | 193 | – | – |
| ch2 | 2512 | 2 | 580 | 290 | 290 | – | – |

A power law fitted to the estimator's 8 'separate' line-bands: 1/n ∝ f^0.92 over 398–2512 Hz, against f^0.53 for the listed modes.

![beam spacing](overlap/figures/overlap-beam-spacing.png)

## Brake

### brake disc 2x2

- ch0: transfer (0.366), acc; sep 11, emp 17, noise 1; m median 0.029 (max 0.065) over 11 bands.
- ch1: transfer (0.495), acc; sep 12, ur 1, emp 15, noise 1; m median 0.044 (max 0.79) over 13 bands.
- ch2: transfer (0.796), acc; sep 12, emp 15, noise 2; m median 0.037 (max 0.14) over 12 bands.

### brake pin H11 asym variation

- ch0: transfer (0.56), acc; ur 1, emp 24, noise 4; m median 0.13 (max 0.13) over 1 bands.
- ch1: transfer (0.567), acc; sep 1, ur 1, emp 23, noise 4; m median 0.25 (max 0.3) over 2 bands.
- ch2: transfer (0.588), acc; ur 2, emp 22, noise 5; m median 0.17 (max 0.21) over 2 bands.
- ch3: transfer (0.603), acc; sep 1, emp 27, noise 1; m median 0.21 (max 0.21) over 1 bands.
- ch4: transfer (0.62), acc; sep 4, ur 1, emp 20, noise 4; m median 0.22 (max 0.74) over 5 bands.

Bands above 2 kHz, all lines: empty 45, noise 15, separate 5. Reasons:

- 21 × empty: no measurable correlation width (noise, or no modes)
- 15 × empty: fewer than 2 peaks (1)
- 15 × noise: noise, no modes, or a high overlap: m reads at the top of the tables (30) and there is no time record or coherence to tell
- 9 × empty: fewer than 2 peaks (0)
- 1 × separate: peaks are separate (m from the peak count 0.21 and from the variance 0.1, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.21 and from the variance 0.12, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.22 and from the variance 0.16, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.43 and from the variance 0.28, both < 0.5)
- 1 × separate: R = 4.05 half-power widths per band is outside the calibration tables (5 to 1000); peaks may merge: n is a lower bound

### brake pin H11 sym variation

- ch0: transfer (0.568), acc; sep 2, ur 4, emp 22, noise 1; m median 0.18 (max 0.35) over 6 bands.
- ch1: transfer (0.561), acc; sep 3, ur 1, emp 21, noise 4; m median 0.29 (max 0.67) over 4 bands.
- ch2: transfer (0.559), acc; sep 1, ur 2, emp 25, noise 1; m median 0.13 (max 0.17) over 3 bands.
- ch3: transfer (0.572), acc; sep 1, emp 28; m median 0.094 (max 0.094) over 1 bands.
- ch4: transfer (0.568), acc; und 1, sep 2, ur 3, emp 20, noise 3; m median 0.27 (max 0.57) over 6 bands.

Bands above 2 kHz, all lines: noise 8, empty 49, separate 7, undecided 1. Reasons:

- 37 × empty: no measurable correlation width (noise, or no modes)
- 8 × noise: noise, no modes, or a high overlap: m reads at the top of the tables (30) and there is no time record or coherence to tell
- 7 × empty: fewer than 2 peaks (0)
- 5 × empty: fewer than 2 peaks (1)
- 2 × separate: peaks are separate (m from the peak count 0.16 and from the variance 0.1, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.2 and from the variance 0.1, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.13 and from the variance 0.11, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.094 and from the variance 0.1, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.15 and from the variance 0.1, both < 0.5)
- 1 × separate: peaks are separate (m from the peak count 0.36 < 0.5)
- 1 × undecided: m 0.57

### brake pin H12 mass

- ch0: transfer (0.499), acc; st 1, und 2, sep 3, emp 23; m median 0.51 (max 6.6) over 6 bands.
- ch1: transfer (0.491), acc; und 2, sep 3, ur 2, emp 22; m median 0.28 (max 1.6) over 7 bands.
- ch2: transfer (0.478), acc; st 1, und 2, sep 1, emp 25; m median 0.73 (max 11) over 4 bands.
- ch3: transfer (0.476), acc; und 3, sep 1, emp 25; m median 0.68 (max 1.3) over 4 bands.

Bands above 2 kHz, all lines: empty 39, undecided 9, statistical 2, under-resolved 1, separate 1. Reasons:

- 18 × empty: no measurable correlation width (noise, or no modes)
- 11 × empty: fewer than 2 peaks (1)
- 10 × empty: fewer than 2 peaks (0)
- 1 × undecided: m 0.63
- 1 × undecided: m 0.97
- 1 × statistical: m 6.6
- 1 × under-resolved: under-resolved, or noise (no time record or coherence to tell)
- 1 × undecided: m 0.77
- 1 × separate: peaks are separate (m from the peak count 0.28 and from the variance 0.42, both < 0.5)
- 1 × undecided: m 1.6
- 1 × undecided: m 0.81
- 1 × undecided: m 0.65
- 1 × statistical: m 11
- 1 × undecided: m 0.69
- 1 × undecided: m 0.67
- 1 × undecided: m 1.3

### brake pin H22 sym mass variation

- ch0: point (0.912), vel; st 1, sep 2, emp 26; m median 0.46 (max 11) over 3 bands.
- ch1: point (0.97), vel; und 1, emp 28; m median 0.67 (max 0.67) over 1 bands.
- ch2: point (0.981), vel; und 1, emp 28; m median 0.6 (max 0.6) over 1 bands.
- ch3: point (0.993), vel; emp 28, noise 1; m median – (max –) over 0 bands.

Bands above 2 kHz, all lines: empty 47, statistical 1, separate 1, undecided 2, noise 1. Reasons:

- 27 × empty: no measurable correlation width (noise, or no modes)
- 13 × empty: fewer than 2 peaks (1)
- 7 × empty: fewer than 2 peaks (0)
- 1 × statistical: m 11
- 1 × separate: peaks are separate (m from the peak count 0.18 and from the variance 0.42, both < 0.5)
- 1 × undecided: m 0.67
- 1 × undecided: m 0.6
- 1 × noise: noise, no modes, or a high overlap: m reads at the top of the tables (30) and there is no time record or coherence to tell

## Instrument admittances and the ruler

Point lines only, 'statistical', 'undecided' and 'separate' bands (and 'under-resolved' in the tables). The files carry no unit string; the calibrated admittances (file name marks them calibrated) are read as (m/s)/N for the mass. Columns: regime, η, m [16–84 %], spacing 1/n (Hz), M (kg) [16–84 %], Re⟨Y⟩ ((m/s)/N).

### keyboard admittance ch0

point (1), measured as vel, range 169–5000 Hz; st 3, und 1, sep 5, ur 1, emp 4.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 501 | under-resolved | 0.0036 | 0.078 [–, –] | 23 [16, 42] | 0.52 [0.29, 0.75] | 0.021 |
| 631 | separate | 0.06 | ≥ 0.19 | ≤ 49 | – | 0.019 |
| 794 | separate | 0.078 | ≥ 0.12 | ≤ 92 | – | 0.025 |
| 1000 | separate | 0.11 | ≥ 0.17 | ≤ 1.2e+02 | – | 0.016 |
| 1259 | separate | 0.073 | ≥ 0.24 | ≤ 97 | – | 0.015 |
| 1585 | separate | 0.039 | ≥ 0.3 | ≤ 73 | – | 0.0094 |
| 1995 | undecided | 0.031 | 2.9 [0, 7] | ≥ 5 | – | 0.0069 |
| 2512 | statistical | 0.012 | 3.5 [1.6, 5.6] | 8.8 [3.6, 34] | – | 0.009 |
| 3162 | statistical | 0.019 | 2.1 [0.57, 4.1] | 29 [8.9, 2e+02] | – | 0.015 |
| 3981 | statistical | 0.019 | 4.7 [1.6, 9.2] | 16 [5.3, 92] | – | 0.018 |

### keyboard admittance ch1

point (1), measured as vel, range 169–5000 Hz; st 6, und 3, sep 1, ur 2, emp 2.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 316 | under-resolved | 0.0063 | 0.14 [–, –] | 15 [10, 26] | 0.3 [0.17, 0.43] | 0.057 |
| 398 | undecided | 0.039 | 1.4 [0, 4] | ≥ 2.4 | – | 0.016 |
| 501 | under-resolved | 0.007 | 0.27 [–, –] | 13 [9.6, 19] | 0.55 [0.37, 0.73] | 0.035 |
| 631 | undecided | 0.021 | 1.3 [0.43, 2.8] | 9.9 [2.8, 49] | – | 0.014 |
| 794 | separate | 0.05 | ≥ 0.27 | ≤ 46 | – | 0.014 |
| 1000 | statistical | 0.015 | 2.2 [0.82, 3.8] | 7.1 [2.5, 34] | – | 0.017 |
| 1259 | statistical | 0.015 | 9 [3.4, 15] | 2.2 [0.77, 10] | – | 0.0076 |
| 1585 | undecided | 0.021 | 3.9 [0, 7.8] | ≥ 2.7 | – | 0.0062 |
| 1995 | statistical | 0.014 | 7.7 [3.1, 13] | 3.6 [1.3, 16] | – | 0.014 |
| 2512 | statistical | 0.013 | ≥ 8.9 | ≤ 2.1 | – | 0.013 |
| 3162 | statistical | 0.019 | 5.3 [1.8, 10] | 11 [3.6, 64] | – | 0.01 |
| 3981 | statistical | 0.02 | 5.6 [1.8, 11] | 14 [4.4, 88] | – | 0.0078 |

### keyboard admittance ch2

point (0.999), measured as vel, range 169–5000 Hz; st 2, und 7, sep 4, ur 1.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 200 | under-resolved | 0.014 | 0.36 [–, –] | 7.7 [5.4, 13] | 10 [5.9, 14] | 0.0033 |
| 251 | separate | 0.047 | 0.41 [0.066, 0.92] | 29 [17, 99] | – | 0.0051 |
| 316 | separate | 0.037 | ≥ 0.45 | ≤ 10 | – | 0.0077 |
| 398 | undecided | 0.026 | 0.64 [0, 1.6] | ≥ 3.9 | – | 0.0071 |
| 501 | separate | 0.046 | ≥ 0.25 | ≤ 29 | – | 0.004 |
| 631 | undecided | 0.038 | 0.97 [0, 2.6] | ≥ 6.1 | – | 0.0099 |
| 794 | undecided | 0.031 | 1.4 [0, 3.4] | ≥ 4.3 | – | 0.0054 |
| 1000 | statistical | 0.016 | 3.7 [1.4, 6.6] | 4.4 [1.6, 23] | – | 0.0064 |
| 1259 | undecided | 0.022 | 1.8 [0.39, 3.6] | 16 [4.4, 1.2e+02] | – | 0.0049 |
| 1585 | statistical | 0.016 | 11 [4.1, 20] | 2.4 [0.83, 12] | – | 0.0047 |
| 1995 | undecided | 0.033 | 2.5 [0, 6.1] | ≥ 6 | – | 0.0048 |
| 2512 | undecided | 0.026 | 3.9 [0, 8.7] | ≥ 4.6 | – | 0.0042 |
| 3162 | separate | 0.047 | ≥ 0.14 | ≤ 2.4e+02 | – | 0.0047 |
| 3981 | undecided | 0.027 | 6.8 [0, 15] | ≥ 4.5 | – | 0.0047 |

### banjo head ch0

point (0.926), measured as vel, range 84–10000 Hz; st 2, und 3, sep 5, emp 10.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 1000 | separate | 0.0062 | 0.053 [0.012, 0.11] | 1.2e+02 [68, 3.9e+02] | – | 0.26 |
| 1259 | separate | 0.0058 | 0.1 [0.038, 0.19] | 73 [48, 1.5e+02] | 0.012 [0.006, 0.018] | 0.29 |
| 1585 | separate | 0.0046 | 0.08 [0.032, 0.14] | 91 [61, 1.8e+02] | 0.01 [0.0051, 0.015] | 0.27 |
| 1995 | separate | 0.003 | 0.092 [0.049, 0.15] | 66 [48, 1.1e+02] | 0.0079 [0.0049, 0.011] | 0.48 |
| 2512 | separate | 0.005 | 0.19 [0.097, 0.32] | 64 [48, 97] | 0.0082 [0.0054, 0.011] | 0.48 |
| 3162 | undecided | 0.0022 | 0.61 [0.45, 0.79] | 11 [7, 18] | 0.037 [0.023, 0.061] | 0.59 |
| 3981 | statistical | 0.0062 | 0.85 [0.54, 1.3] | 29 [14, 60] | – | 0.63 |
| 5012 | undecided | 0.0054 | 0.71 [0.46, 1] | 38 [19, 75] | 0.012 [0.006, 0.024] | 0.55 |
| 6310 | statistical | 0.0044 | 0.82 [0.55, 1.1] | 33 [18, 64] | 0.012 [0.0062, 0.022] | 0.62 |
| 7943 | undecided | 0.0041 | 0.7 [0.47, 0.97] | 46 [25, 87] | 0.0079 [0.0042, 0.014] | 0.69 |

### banjo head ch1

point (0.979), measured as vel, range 84–10000 Hz; st 4, und 6, sep 3, emp 7.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 398 | undecided | 0.028 | 1.6 [0, 3.6] | ≥ 1.8 | – | 0.042 |
| 501 | separate | 0.032 | 0.28 [0.053, 0.65] | 58 [34, 2e+02] | – | 0.23 |
| 794 | separate | 0.016 | 0.35 [0.13, 0.74] | 37 [25, 66] | 0.04 [0.022, 0.058] | 0.17 |
| 1000 | undecided | 0.044 | 1.1 [0, 3.3] | ≥ 8.7 | – | 0.22 |
| 1259 | undecided | 0.0092 | 0.71 [0.4, 1.2] | 16 [7, 39] | – | 0.084 |
| 1585 | statistical | 0.012 | 1.4 [0.67, 2.3] | 14 [5.4, 42] | – | 0.059 |
| 1995 | undecided | 0.0093 | 0.73 [0.42, 1.2] | 25 [11, 61] | – | 0.028 |
| 2512 | statistical | 0.0045 | 3.7 [2.5, 4.8] | 3.1 [1.6, 6.3] | 3.1 [1.5, 5.9] | 0.026 |
| 3162 | undecided | 0.034 | 3.4 [0, 8.8] | ≥ 7 | – | 0.043 |
| 3981 | statistical | 0.0095 | 6.4 [3.5, 10] | 5.9 [2.4, 17] | – | 0.031 |
| 5012 | separate | 0.06 | ≥ 0.098 | ≤ 5.8e+02 | – | 0.014 |
| 6310 | undecided | 0.021 | 1.1 [0.35, 2.3] | 1.2e+02 [36, 5.8e+02] | – | 0.012 |
| 7943 | statistical | 0.0049 | 7.1 [5, 9.5] | 5.5 [2.8, 11] | 4.8 [2.4, 9.3] | 0.0096 |

### banjo head ch2

point (0.95), measured as vel, range 84–10000 Hz; st 4, und 1, sep 7, ur 1, emp 7.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 501 | separate | 0.0071 | 0.062 [0.014, 0.13] | 58 [34, 2e+02] | – | 0.23 |
| 631 | under-resolved | 0.0025 | 0.021 [–, –] | 73 [43, 2.5e+02] | – | 0.18 |
| 794 | separate | 0.0061 | 0.08 [0.026, 0.15] | 61 [39, 1.4e+02] | 0.028 [0.012, 0.043] | 0.15 |
| 1000 | separate | 0.0055 | 0.048 [0.011, 0.097] | 1.2e+02 [68, 3.9e+02] | – | 0.26 |
| 1259 | separate | 0.011 | 0.23 [0.093, 0.44] | 58 [40, 1.1e+02] | 0.011 [0.0063, 0.016] | 0.38 |
| 1585 | separate | 0.004 | 0.12 [0.058, 0.2] | 52 [38, 84] | 0.012 [0.0072, 0.016] | 0.41 |
| 1995 | separate | 0.0034 | 0.15 [0.08, 0.24] | 46 [35, 67] | 0.0084 [0.0058, 0.011] | 0.64 |
| 2512 | separate | 0.0032 | 0.21 [0.12, 0.32] | 39 [31, 52] | 0.01 [0.0076, 0.013] | 0.63 |
| 3162 | undecided | 0.0035 | 0.52 [0.36, 0.72] | 21 [12, 38] | 0.015 [0.0083, 0.027] | 0.8 |
| 3981 | statistical | 0.0029 | 0.97 [0.71, 1.2] | 12 [7, 21] | 0.023 [0.013, 0.04] | 0.9 |
| 5012 | statistical | 0.0018 | 1.5 [1.2, 1.8] | 5.9 [3.7, 9.4] | 0.06 [0.038, 0.095] | 0.7 |
| 6310 | statistical | 0.0031 | 1.9 [1.4, 2.4] | 11 [6, 19] | 0.023 [0.013, 0.041] | 1 |
| 7943 | statistical | 0.0046 | 1.8 [1.2, 2.5] | 20 [11, 42] | 0.011 [0.0051, 0.02] | 1.2 |

### banjo head ch3

point (0.996), measured as vel, range 84–10000 Hz; st 8, und 2, sep 4, ur 1, emp 5.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 158 | under-resolved | 0.01 | 0.09 [–, –] | 18 [11, 62] | – | 0.028 |
| 251 | separate | 0.043 | 0.37 [0.057, 0.87] | 29 [17, 99] | – | 0.0043 |
| 316 | separate | 0.014 | 0.29 [0.11, 0.6] | 15 [10, 26] | 0.35 [0.19, 0.51] | 0.049 |
| 501 | separate | 0.12 | ≥ 0.18 | ≤ 58 | – | 0.2 |
| 631 | separate | 0.013 | 0.11 [0.024, 0.25] | 73 [43, 2.5e+02] | – | 0.15 |
| 794 | undecided | 0.04 | 0.87 [0, 2.4] | ≥ 8.4 | – | 0.22 |
| 1000 | statistical | 0.013 | 1.3 [0.6, 2.2] | 10 [3.8, 31] | – | 0.24 |
| 1585 | statistical | 0.0063 | 1.6 [0.98, 2.3] | 6.2 [3.1, 14] | – | 0.11 |
| 1995 | statistical | 0.014 | 2.8 [1.1, 4.6] | 10 [3.8, 44] | – | 0.061 |
| 2512 | statistical | 0.0045 | 3.5 [2.4, 4.6] | 3.2 [1.7, 6.6] | 1.5 [0.73, 2.8] | 0.052 |
| 3162 | statistical | 0.0079 | 14 [8, 21] | 1.8 [0.8, 5.2] | – | 0.053 |
| 3981 | statistical | 0.0047 | 15 [10, 20] | 1.2 [0.65, 2.7] | – | 0.048 |
| 5012 | statistical | 0.0066 | 8.8 [5.5, 12] | 3.8 [1.8, 9.2] | – | 0.036 |
| 6310 | undecided | 0.029 | 2.3 [0, 5.3] | ≥ 19 | – | 0.039 |
| 7943 | statistical | 0.013 | ≥ 11 | ≤ 5.1 | – | 0.04 |

### cello-1

point (1), measured as vel, range 169–10000 Hz; st 4, und 4, sep 2, ur 1, emp 6.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 316 | under-resolved | 0.0088 | 0.12 [–, –] | 24 [15, 58] | 0.58 [0.25, 0.92] | 0.018 |
| 398 | separate | 0.025 | ≥ 0.18 | ≤ 18 | – | 0.014 |
| 501 | undecided | 0.02 | 0.65 [0, 1.4] | ≥ 4.6 | – | 0.0084 |
| 631 | undecided | 0.041 | 1.3 [0, 3.6] | ≥ 4.5 | – | 0.01 |
| 794 | statistical | 0.015 | 1.8 [0.7, 3.1] | 6.6 [2.4, 29] | – | 0.021 |
| 1000 | statistical | 0.017 | 4.3 [1.6, 7.7] | 3.9 [1.4, 19] | – | 0.033 |
| 1259 | undecided | 0.046 | 1.6 [0, 5.4] | ≥ 6.1 | – | 0.018 |
| 1585 | separate | 0.054 | ≥ 0.28 | ≤ 91 | – | 0.0078 |
| 1995 | undecided | 0.029 | 3.6 [0, 8.5] | ≥ 4 | – | 0.022 |
| 2512 | statistical | 0.017 | 13 [4.6, 24] | 3.4 [1.1, 18] | – | 0.041 |
| 3162 | statistical | 0.045 | ≥ 7.1 | ≤ 9.6 | – | 0.023 |

### cello-2

point (1), measured as vel, range 169–10000 Hz; st 4, und 1, sep 1, ur 4, emp 6, noise 1.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 316 | under-resolved | 0.0092 | 0.12 [–, –] | 24 [15, 58] | 0.68 [0.29, 1.1] | 0.015 |
| 398 | separate | 0.044 | ≥ 0.072 | ≤ 46 | – | 0.025 |
| 501 | under-resolved | 0.0052 | 0.09 [–, –] | 29 [19, 58] | 0.73 [0.37, 1.1] | 0.012 |
| 631 | under-resolved | 0.0049 | 0.17 [–, –] | 18 [13, 28] | 0.48 [0.31, 0.65] | 0.029 |
| 1000 | under-resolved | 0.0034 | 0.16 [–, –] | 21 [16, 30] | 0.4 [0.28, 0.52] | 0.03 |
| 1259 | statistical | 0.0077 | 6.9 [4.1, 10] | 1.4 [0.63, 3.8] | – | 0.014 |
| 1585 | statistical | 0.014 | 3.8 [1.6, 6.2] | 5.8 [2.3, 26] | – | 0.0077 |
| 1995 | statistical | 0.011 | 6.1 [3, 9.9] | 3.7 [1.4, 13] | – | 0.023 |
| 2512 | statistical | 0.0073 | ≥ 18 | ≤ 0.78 | – | 0.032 |
| 3162 | undecided | 0.027 | 17 [0, ∞] | ≤ 4.9 | – | 0.024 |

### admittance

point (0.998), measured as vel, range 84–5000 Hz; st 2, und 5, sep 2, ur 1, emp 7. No mass: no band's mass interval is within ×4.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 126 | under-resolved | 0.0099 | 0.086 [–, –] | 15 [8.5, 50] | – | 0.0075 |
| 158 | separate | 0.06 | ≥ 0.097 | ≤ 18 | – | 0.0098 |
| 251 | separate | 0.054 | 0.47 [0.079, 1.3] | 29 [17, 99] | – | 0.004 |
| 794 | undecided | 0.032 | 4.1 [0, 9.8] | ≥ 1.5 | – | 0.018 |
| 1000 | undecided | 0.03 | 1.5 [0, 3.5] | ≥ 5 | – | 0.032 |
| 1585 | undecided | 0.031 | 0.72 [0, 1.9] | ≥ 16 | – | 0.069 |
| 1995 | undecided | 0.038 | 3.1 [0, 8.5] | ≥ 5.1 | – | 0.065 |
| 2512 | undecided | 0.019 | 0.77 [0, 1.6] | ≥ 19 | – | 0.064 |
| 3162 | statistical | 0.011 | 2.4 [1.2, 3.8] | 15 [6.1, 46] | – | 0.019 |
| 3981 | statistical | 0.012 | 2.5 [1.2, 4.1] | 19 [7.5, 64] | – | 0.012 |

### guitar

point (1), measured as vel, range 169–18000 Hz; st 4, und 7, sep 1, ur 2, emp 3, noise 3.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 251 | under-resolved | 0.0054 | 0.047 [–, –] | 29 [17, 99] | – | 0.038 |
| 398 | separate | 0.021 | 0.37 [0.12, 0.9] | 23 [15, 46] | 1.9 [0.93, 2.8] | 0.0059 |
| 501 | undecided | 0.028 | 0.68 [0, 1.7] | ≥ 5 | – | 0.006 |
| 631 | under-resolved | 0.0046 | 0.06 [–, –] | 49 [31, 1.1e+02] | 0.81 [0.34, 1.3] | 0.0064 |
| 794 | undecided | 0.017 | 1.1 [0.43, 2.2] | 12 [3.8, 49] | – | 0.0043 |
| 1000 | undecided | 0.023 | 0.57 [0, 1.4] | ≥ 11 | – | 0.0078 |
| 1259 | statistical | 0.014 | 1.8 [0.72, 3.1] | 10 [3.7, 42] | – | 0.0057 |
| 1585 | undecided | 0.036 | 1 [0, 2.6] | ≥ 14 | – | 0.0056 |
| 1995 | undecided | 0.026 | 1.1 [0, 2.6] | ≥ 12 | – | 0.0046 |
| 2512 | statistical | 0.016 | 7.3 [2.7, 13] | 5.5 [1.9, 28] | – | 0.0071 |
| 3981 | statistical | 0.014 | 11 [4.6, 19] | 5 [1.8, 23] | – | 0.0047 |
| 5012 | undecided | 0.021 | 3.6 [0, 7.1] | ≥ 9 | – | 0.0038 |
| 6310 | statistical | 0.016 | 1.8 [0.63, 3.3] | 58 [20, 2.9e+02] | – | 0.0032 |
| 7943 | undecided | 0.034 | 2.3 [0, 5.8] | ≥ 26 | – | 0.0084 |

### ruler grid acc ch9

point (0.91), measured as acc, range 84–5000 Hz; st 1, und 2, sep 2, ur 1, emp 11. No mass: set the TF unit in Calibrate to get a mass.

| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |
|---|---|---|---|---|---|---|
| 501 | under-resolved | 0.002 | 0.027 [–, –] | 39 [24, 91] | – | 0.00028 |
| 794 | undecided | 0.015 | 1 [0.42, 1.9] | 12 [4, 43] | – | 0.00023 |
| 1000 | undecided | 0.028 | 1.9 [0, 4.4] | ≥ 3.8 | – | 0.00019 |
| 2512 | separate | 0.024 | 0.21 [0.038, 0.51] | 2.9e+02 [1.7e+02, 9.9e+02] | – | 0.00016 |
| 3162 | statistical | 0.0039 | 0.94 [0.64, 1.3] | 13 [7.2, 25] | – | 0.00015 |
| 3981 | separate | 0.022 | 0.19 [0.036, 0.48] | 4.6e+02 [2.7e+02, 1.6e+03] | – | 0.0001 |

Bands with a variance m ('statistical' or 'undecided') that are 'undecided' (the interval reaches below 0.5), and of them those open below the tables' grid (shown as 0): instrument and ruler point lines 42/86 'undecided' (31 open below the grid, m_lo = 0); every point line of every file 44/89 'undecided' (33 open below the grid, m_lo = 0).

### Against Woodhouse & Langley (2012)

Values read from the paper's figures at third-octave centres (`WL_*` in the script): Fig 6 (500–3150 Hz) and Fig 17b off the figures' pixels, on axes calibrated from the tick marks; Fig 6 at 4000 Hz, Figs 5, 7, 8, 13c and 16c by eye, with a reading error of perhaps 10–20 %. The paper has no cellos, keyboard instruments, banjo heads or rulers: those lines are plausibility checks only (figure above). The unnamed calibrated admittance has a bridge hill (Re⟨Y⟩ rising to ~0.07 (m/s)/N at 1.6–2.5 kHz and falling above), the violin signature, so it is compared with the paper's violins; that identification is an assumption. Criterion: within a factor of 2. Our bands are third octaves; the paper averaged over a fixed 1 kHz band, which smooths its curves more than ours.

**Unnamed admittance against the violins** (m: Fig 6 test violin, Eq 19; range: Fig 17b six violins; spacing: Fig 7; mass: Fig 8; Re⟨Y⟩: Fig 5). "×2?" judges our point value; "in?" asks whether the paper's value lies inside our 16–84 % interval (≥ / ≤: an interval open at one end):

| band (Hz) | regime | m [16–84 %] | Fig 6 | ×2? | in? | Fig 17b | 1/n [16–84 %] (Hz) | Fig 7 | ×2? | in? | M (kg) | Fig 8 | ×2? | Re⟨Y⟩ | Fig 5 | ×2? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 800 | undecided | 4.1 [0, 9.8] | 0.5 | no | yes | 0.32–0.56 | ≥ 1.5 | 90 | no | yes | – | 0.18 | – | 0.018 | 0.022 | yes |
| 1000 | undecided | 1.5 [0, 3.5] | 0.68 | no | yes | 0.27–0.78 | ≥ 5 | 30 | yes | yes | – | 0.42 | – | 0.032 | 0.027 | yes |
| 1600 | undecided | 0.72 [0, 1.9] | 1.9 | no | no | 1.25–3.2 | ≥ 16 | 22 | no | yes | – | 0.31 | – | 0.069 | 0.04 | yes |
| 2000 | undecided | 3.1 [0, 8.5] | 4.6 | yes | yes | 1.6–3.5 | ≥ 5.1 | 9 | no | yes | – | 0.75 | – | 0.065 | 0.045 | yes |
| 2500 | undecided | 0.77 [0, 1.6] | 2.9 | no | no | 1–2.5 | ≥ 19 | 15 | no | no | – | 0.3 | – | 0.064 | 0.049 | yes |
| 3150 | statistical | 2.4 [1.2, 3.8] | 4 | yes | no | 0.5–2.1 | 15 [6.1, 46] | 15 | yes | yes | – | 0.7 | – | 0.019 | 0.027 | yes |
| 4000 | statistical | 2.5 [1.2, 4.1] | 6 | no | no | 1.8–3.9 | 19 [7.5, 64] | 13 | yes | yes | – | 1.3 | – | 0.012 | 0.015 | yes |

Within a factor of 2 (point values): m 2/7; spacing 3/7; mass 0/0; Re<Y> 7/7. The paper's value inside our interval: m 3/7; spacing 6/7.

**Guitar against the paper's guitars** (Re⟨Y⟩: Fig 16c, two guitars; Q: Fig 13c, 24 guitars, the spread at that frequency). The paper gives no m, spacing or mass for its guitars.

| band (Hz) | regime | Re⟨Y⟩ | Fig 16c | ×2? | η | Q = 1/η | Fig 13c Q | in range? |
|---|---|---|---|---|---|---|---|---|
| 501 | undecided | 0.006 | 0.0078–0.0088 | yes | 0.028 | 36 | 40–100 | no |
| 794 | undecided | 0.0043 | 0.0075–0.0079 | yes | 0.017 | 59 | 43–83 | yes |
| 1000 | undecided | 0.0078 | 0.0073–0.0075 | yes | 0.023 | 43 | 45–75 | no |
| 1259 | statistical | 0.0057 | 0.007–0.0072 | yes | 0.014 | 71 | 39–77 | yes |
| 1585 | undecided | 0.0056 | 0.0066–0.0068 | yes | 0.036 | 28 | 34–78 | no |
| 1995 | undecided | 0.0046 | 0.0063–0.0065 | yes | 0.026 | 39 | 30–80 | yes |
| 2512 | statistical | 0.0071 | 0.0056–0.0067 | yes | 0.016 | 63 | 28–77 | yes |
| 3981 | statistical | 0.0047 | 0.0012–0.0037 | yes | 0.014 | 71 | 25–70 | no |

Guitar: Re⟨Y⟩ within a factor of 2 of the two curves in 8/8 bands; Q inside the 24 guitars' spread in 4/8.

![instruments](overlap/figures/overlap-instruments.png)

## Threshold tuning

`POINT_FRACTION` = 0.9. The fraction of bins with Re Y > 0 over the analysis range, for the type 'auto' resolved to, every line; "by name" is what the file name states (H11 / H22, a calibrated admittance: point; H12: transfer).

| group | lines | fractions (sorted) |
|---|---|---|
| point by name | 25 | 0.56, 0.56, 0.56, 0.57, 0.57, 0.57, 0.57, 0.59, 0.60, 0.62, 0.91, 0.93, 0.95, 0.97, 0.98, 0.98, 0.99, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00 |
| transfer by name | 4 | 0.48, 0.48, 0.49, 0.50 |
| not stated | 75 | 0.16, 0.24, 0.34, 0.35, 0.37, 0.40, 0.42, 0.42, 0.42, 0.44, 0.44, 0.44, 0.44, 0.45, 0.45, 0.45, 0.45, 0.45, 0.46, 0.46, 0.47, 0.47, 0.48, 0.48, 0.48, 0.48, 0.49, 0.49, 0.49, 0.49, 0.49, 0.49, 0.49, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.51, 0.51, 0.51, 0.52, 0.52, 0.52, 0.53, 0.54, 0.54, 0.55, 0.55, 0.55, 0.56, 0.56, 0.56, 0.57, 0.57, 0.58, 0.59, 0.60, 0.60, 0.61, 0.62, 0.68, 0.69, 0.69, 0.69, 0.70, 0.70, 0.72, 0.78, 0.80, 0.87, 0.91 |

Lines that read point, by fraction: keyboard admittance ch0 1.000, keyboard admittance ch1 1.000, cello-2 line 1.000, guitar line 1.000, cello-1 line 1.000, keyboard admittance ch2 0.999, admittance line 0.998, banjo head ch3 0.996, brake pin H22 sym mass variation ch3 0.993, brake pin H22 sym mass variation ch2 0.981, banjo head ch1 0.979, brake pin H22 sym mass variation ch1 0.970, banjo head ch2 0.950, banjo head ch0 0.926, brake pin H22 sym mass variation ch0 0.912, ruler grid acc ch9 0.910, beam ch2 0.872.

Peak prominence (unchanged): `PEAK_PROMINENCE` = 0.03 of the local rms √P (−30 dB), and a width at half prominence of at least max(1, 0.5·hw_bins) bins; with a time record also 3× the noise floor's rms |Y|.

### The kind with the type forced

The lines whose file name states the kind, estimated again with the measured-as type 'auto', 'acc' and 'vel', over the analysis range and over 0.5–8 kHz (clipped to the analysis range). Each cell: the range of the point fraction over the file's lines, then how many lines the estimator classed point (a fraction ≥ 0.9 or ≤ 0.1); for 'auto' also the type it resolved to. "Fit type": the type the peak fits support (Reference A).

| label | by name | lines | fit type | auto, analysis range | acc, analysis range | vel, analysis range | auto, 0.5–8 kHz | acc, 0.5–8 kHz | vel, 0.5–8 kHz |
|---|---|---|---|---|---|---|---|---|---|
| brake pin H11 asym variation | point | 5 | vel 2, acc 3 | 0.56–0.62, point 0/5 (acc 5) | 0.56–0.62, point 0/5 | 0.59–0.72, point 0/5 | 0.33–0.43, point 0/5 (acc 5) | 0.33–0.43, point 0/5 | 0.83–0.89, point 0/5 |
| brake pin H11 sym variation | point | 5 | vel 5 | 0.56–0.57, point 0/5 (acc 5) | 0.56–0.57, point 0/5 | 0.62–0.86, point 0/5 | 0.30–0.96, point 1/5 (acc 4, vel 1) | 0.30–0.52, point 0/5 | 0.69–0.96, point 1/5 |
| brake pin H12 mass | transfer | 4 | vel 3, acc 1 | 0.48–0.50, point 0/4 (acc 4) | 0.48–0.50, point 0/4 | 0.16–0.18, point 0/4 | 0.17–0.31, point 0/4 (acc 4) | 0.17–0.31, point 0/4 | 0.10–0.22, point 0/4 |
| brake pin H22 sym mass variation | point | 4 | acc 1, none 3 | 0.91–0.99, point 4/4 (vel 4) | 0.69–0.72, point 0/4 | 0.91–0.99, point 4/4 | 0.96–1.00, point 4/4 (vel 4) | 0.34–0.40, point 0/4 | 0.96–1.00, point 4/4 |
| keyboard admittance | point | 3 | vel 3 | 1.00–1.00, point 3/3 (vel 3) | 0.18–0.43, point 0/3 | 1.00–1.00, point 3/3 | 1.00–1.00, point 3/3 (vel 3) | 0.14–0.39, point 0/3 | 1.00–1.00, point 3/3 |
| banjo head | point | 4 | vel 4 | 0.93–1.00, point 4/4 (vel 4) | 0.08–0.95, point 3/4 | 0.93–1.00, point 4/4 | 0.94–1.00, point 4/4 (vel 4) | 0.05–0.95, point 3/4 | 0.94–1.00, point 4/4 |
| cello-1 | point | 1 | vel 1 | 1.00–1.00, point 1/1 (vel 1) | 0.19–0.19, point 0/1 | 1.00–1.00, point 1/1 | 1.00–1.00, point 1/1 (vel 1) | 0.22–0.22, point 0/1 | 1.00–1.00, point 1/1 |
| cello-2 | point | 1 | vel 1 | 1.00–1.00, point 1/1 (vel 1) | 0.17–0.17, point 0/1 | 1.00–1.00, point 1/1 | 1.00–1.00, point 1/1 (vel 1) | 0.18–0.18, point 0/1 | 1.00–1.00, point 1/1 |
| admittance | point | 1 | vel 1 | 1.00–1.00, point 1/1 (vel 1) | 0.36–0.36, point 0/1 | 1.00–1.00, point 1/1 | 1.00–1.00, point 1/1 (vel 1) | 0.30–0.30, point 0/1 | 1.00–1.00, point 1/1 |
| guitar | point | 1 | vel 1 | 1.00–1.00, point 1/1 (vel 1) | 0.71–0.71, point 0/1 | 1.00–1.00, point 1/1 | 1.00–1.00, point 1/1 (vel 1) | 0.66–0.66, point 0/1 | 1.00–1.00, point 1/1 |

Point by name (25 lines), classed point: auto, analysis range 15/25; acc, analysis range 3/25; vel, analysis range 15/25; auto, 0.5–8 kHz 16/25; acc, 0.5–8 kHz 3/25; vel, 0.5–8 kHz 16/25.

Transfer by name (4 lines), classed transfer: auto, analysis range 4/4; acc, analysis range 4/4; vel, analysis range 4/4; auto, 0.5–8 kHz 4/4; acc, 0.5–8 kHz 4/4; vel, 0.5–8 kHz 4/4.

![point fractions](overlap/figures/overlap-point-fractions.png)

## α diagnostics

`alpha_fit` per line with at least 4 fitted modes (mean(c²)/mean(c)² for a point FRF, √(mean(c⁴)/mean(c²)²) for a transfer FRF, c = a·cos φ; 16–84 % bootstrap). Gaussian mode shapes give 3 in both forms. Never applied.

| label | line | kind | modes | α_fit [16–84 %] | fit source |
|---|---|---|---|---|---|
| 3C6 p2 noise 30s | line | transfer | 5 | 1.08 [1.02, 1.12] | peaks |
| 4C6 plate | line 0 | transfer | 4 | 1.56 [1.19, 1.61] | peaks |
| beam | ch1 | transfer | 9 | 1.52 [1.3, 1.74] | peaks |
| beam | ch2 | transfer | 7 | 1.09 [1.05, 1.11] | peaks |
| brake disc 2x2 | ch0 | transfer | 27 | 1.63 [1.46, 1.81] | peaks |
| brake disc 2x2 | ch1 | transfer | 34 | 1.56 [1.44, 1.68] | peaks |
| brake disc 2x2 | ch2 | transfer | 33 | 2.92 [2.2, 3.09] | peaks |
| brake pin H11 asym variation | ch4 | transfer | 5 | 1.2 [1.06, 1.37] | peaks |
| brake pin H11 sym variation | ch0 | transfer | 6 | 1.57 [1.32, 1.76] | peaks |
| brake pin H11 sym variation | ch1 | transfer | 6 | 1.43 [1.23, 1.75] | peaks |
| brake pin H12 mass | ch0 | transfer | 4 | 1.51 [1.21, 1.94] | peaks |
| keyboard admittance | ch2 | point | 4 | 1.28 [1.13, 1.35] | peaks |
| banjo head | ch0 | point | 13 | 1.29 [1.13, 1.38] | peaks |
| banjo head | ch1 | point | 4 | 1.29 [1.06, 1.31] | peaks |
| banjo head | ch2 | point | 27 | 1.41 [1.31, 1.49] | peaks |
| banjo head | ch3 | point | 7 | 2.42 [1.72, 3.35] | peaks |
| cello-2 | line | point | 5 | 1.23 [1.08, 1.36] | peaks |
| guitar | line | point | 4 | 1.87 [1.27, 1.9] | peaks |
| ruler grid acc | ch2 | transfer | 4 | 1.29 [1.11, 1.46] | peaks |
| ruler grid acc | ch3 | transfer | 4 | 1.59 [1.08, 1.6] | peaks |
| ruler grid acc | ch5 | transfer | 4 | 1.41 [1.1, 1.41] | peaks |
| 4C6 6modes | line 0 | transfer | 6 | 2.04 [1.41, 2.41] | file |
| 4C6 6modes | line 1 | transfer | 6 | 1.58 [1.25, 1.7] | file |
| 4C6 6modes | line 2 | transfer | 6 | 1.59 [1.27, 1.97] | file |
| 4C6 6modes | line 3 | transfer | 6 | 1.69 [1.32, 1.78] | file |
| 4C6 6modes | line 4 | transfer | 6 | 2.09 [1.36, 2.12] | file |
| 4C6 6modes | line 5 | transfer | 6 | 1.58 [1.33, 2.02] | file |
| 4C6 6modes | line 6 | transfer | 6 | 1.66 [1.36, 2.2] | file |
| 4C6 6modes | line 7 | transfer | 6 | 1.82 [1.41, 2.21] | file |
| 4C6 6modes | line 8 | transfer | 6 | 2.25 [1.32, 2.29] | file |
| 4C6 6modes | line 9 | transfer | 6 | 1.5 [1.22, 1.81] | file |
| 4C6 6modes | line 10 | transfer | 6 | 1.85 [1.41, 2.41] | file |
| 4C6 6modes | line 11 | transfer | 6 | 1.64 [1.15, 1.71] | file |
| 4C6 6modes | line 12 | transfer | 6 | 1.66 [1.31, 1.83] | file |
| 4C6 6modes | line 13 | transfer | 6 | 2.11 [1.41, 2.17] | file |
| 4C6 6modes | line 14 | transfer | 6 | 1.43 [1.21, 1.66] | file |
| 4C6 6modes | line 15 | transfer | 6 | 1.58 [1.31, 1.82] | file |
| 4C6 6modes | line 16 | transfer | 6 | 1.57 [1.31, 1.96] | file |
| 4C6 6modes | line 17 | transfer | 6 | 1.45 [1.23, 1.72] | file |
| 4C6 6modes | line 18 | transfer | 6 | 2.23 [1.55, 2.32] | file |
| 4C6 6modes | line 19 | transfer | 6 | 1.64 [1.35, 2.01] | file |
| 4C6 6modes | line 20 | transfer | 6 | 1.52 [1.25, 1.79] | file |
| 4C6 6modes | line 21 | transfer | 6 | 1.92 [1.39, 2.02] | peaks |
| 4C6 6modes | line 22 | transfer | 6 | 1.55 [1.28, 1.92] | file |
| 4C6 6modes | line 23 | transfer | 6 | 1.22 [1.11, 1.31] | file |
| 4C6 modal fit | line 0 | transfer | 6 | 1.58 [1.26, 1.7] | file |
| 4C6 modal fit | line 1 | transfer | 6 | 1.31 [1.16, 1.51] | file |
| 4C6 modal fit | line 2 | transfer | 6 | 1.73 [1.3, 1.8] | file |
| 4C6 modal fit | line 3 | transfer | 6 | 1.59 [1.23, 1.65] | file |
| 4C6 modal fit | line 4 | transfer | 6 | 1.92 [1.07, 1.93] | file |
| 4C6 modal fit | line 5 | transfer | 6 | 1.3 [1.12, 1.37] | file |
| 4C6 modal fit | line 6 | transfer | 6 | 1.25 [1.12, 1.32] | file |
| 4C6 modal fit | line 7 | transfer | 6 | 1.31 [1.13, 1.38] | file |
| 4C6 modal fit | line 8 | transfer | 6 | 1.25 [1.12, 1.39] | file |
| 4C6 modal fit | line 9 | transfer | 6 | 1.93 [1.4, 2.29] | file |
| 4C6 modal fit | line 10 | transfer | 6 | 1.16 [1.06, 1.28] | file |
| 4C6 modal fit | line 11 | transfer | 6 | 1.23 [1.1, 1.34] | file |
| 4C6 modal fit | line 12 | transfer | 6 | 1.32 [1.14, 1.43] | file |
| 4C6 modal fit | line 13 | transfer | 6 | 1.32 [1.13, 1.44] | file |
| 4C6 modal fit | line 14 | transfer | 6 | 1.54 [1.26, 1.77] | file |
| 4C6 modal fit | line 15 | transfer | 6 | 1.09 [1.04, 1.12] | file |
| 4C6 modal fit | line 16 | transfer | 6 | 1.43 [1.03, 1.44] | file |
| 4C6 modal fit | line 17 | transfer | 6 | 1.31 [1.13, 1.39] | file |
| 4C6 modal fit | line 18 | transfer | 6 | 1.29 [1.13, 1.48] | file |
| 4C6 modal fit | line 19 | transfer | 6 | 1.36 [1.15, 1.47] | file |

- transfer: 58 lines, median α_fit 1.55 (16–84 % 1.29–1.85).
- point: 7 lines, median α_fit 1.29 (16–84 % 1.27–1.89).

## Wrong-model bias (Task 11)

<!-- hand:wrong-model -->
Quoted from the Task 11 acceptance run: synthetic bands whose natural frequencies are Poisson-spaced ('random'), read once with the GOE tables ('wl', the default) and once with the matching 'random' tables. 30 seeds; the m and η columns are medians of m/m_true and η/η_true over the seeds with a variance m, 'statistical' or 'undecided' (count in brackets; the 'statistical' seeds before round 2, the same counts). Printed by `test_wrong_spacing_model_bias_is_printed`, which asserts only that both reads give at least 10 seeds with a variance m (R74), each with a finite m. Since round 2 some of them are 'undecided': read as wl, 11 of 28 at m = 1, 1 of 29 at m = 3, 0 of 30 at m = 10, 5 of 30 for the transfer line.

| m | R | kind | m/m_true read as wl | read as random | η/η_true as wl / as random | coverage as wl |
|---|---|---|---|---|---|---|
| 1 | 100 | point | 0.742 (28) | 0.975 (30) | 1.131 / 1.043 | 9/28 |
| 3 | 100 | point | 0.648 (29) | 0.924 (29) | 1.232 / 1.175 | 5/29 |
| 10 | 100 | point | 0.694 (30) | 1.020 (30) | 0.990 / 0.965 | 2/30 |
| 3 | 100 | transfer | 0.642 (30) | 0.910 (30) | 0.966 / 0.943 | 22/30 |
| 1 | 1000 | point (scratch, 40 seeds) | 0.754 (32) | — | 1.076 | 0/32 |

Reading Poisson-spaced modes with the GOE tables gives m about 25–35 % low, and the 16–84 % interval then misses the truth in most seeds (coverage 0/32 to 9/28 for point lines). The wrong table also moves η a little, because the η fixed point uses m. Nothing in a measured FRF says which spacing statistics it has, so the choice is the user's (`spacing=`); the lab files below were all read with the default 'wl'.
<!-- /hand:wrong-model -->

## Timings

Native CPython on this machine, best of 3 (5 for the short calls), wall clock. The pyodide budgets are measured in plan 2.

| what | size | settings | time (s) | budget (s) | |
|---|---|---|---|---|---|
| beam set, 3 lines | 262145 bins | default range, no decay | 0.453 | 1 | within |
| beam set, 3 lines | 262145 bins | third octaves to 20 kHz, no decay | 0.290 | 1 | within |
| beam set, 3 lines | 262145 bins | third octaves to 20 kHz, band decay | 2.164 | 1 | OVER |
| beam set, one band | 1 kHz band | evidence() | 0.001 | 0.2 | within |
| 4C6 plate, 1 line | 4501 bins | default range | 0.012 | 1 | within |

## Findings and proposals

<!-- hand:findings -->
Each criterion of the brief, pass or miss, with the numbers; then the likely cause and a proposed change for each miss. Findings 3, 5, 8 and 9 were acted on after the final review (R57, R58, R59, R55) and each says what changed; finding 18 gains a caution (R56). Round 2 (2026-12-06) acted on proposals 1(a), 2(a), 2(c) and 4(b) (R67–R71); those findings say what changed, and the numbers in findings 9, 10, 12 and 18 moved with them. The other proposals have not been acted on. Where a criterion compares the estimator's m, n, M or η with a reference, the bands with a variance m count, 'statistical' or 'undecided'.

### Criteria

| Criterion | Result | Numbers |
|---|---|---|
| Reference A, 'separate' bands: η within 1.5× of fitted 2ζ | **pass on the median, miss per band; the peak fits are partly circular** | independent fits (the files' own, 32 bands, all 4C6): median 1.14 (16–84 % 0.96–1.94), 66 % within 1.5×, 84 % within 2×; peak fits seeded by the estimator (its own peaks, windows of 5 of its widths, only its 'separate'/'under-resolved' bands; 60 bands): 0.93 (0.57–1.27), 70 % / 90 %; both sources 1.02 over 92 bands |
| Reference A, 'statistical' and 'undecided' bands | **not testable** (no fits there by design) | against band decay 1.70× (1.04–4.92), 89 bands ('statistical' 1.37× over 38, 'undecided' 1.93× over 51; before round 2 1.70× (1.03–4.96) over 98 'statistical'); decay itself 0.74× the fits |
| `UNDER_RESOLVED_BINS = 3` in the right place | **pass** | fitted width < 3 bins: 25/25 flagged (23 against independent fits); 3–6 bins: 13/27 flagged, those 13 reading η 0.54 of the fit (median) and the 14 passed 0.98; 6–9 bins: 1/5 flagged; ≥ 9 bins: 0/74 |
| Reference B, each line against pooled (4C6 plate, brake variation sets) | **pass** where both give a value; consistent where the lines give only bounds | e.g. 4C6 plate 631 Hz pooled 0.078 [0.047, 0.12] vs lines 0.076 (0.063–0.098); 794 Hz 0.16 [0.11, 0.22] vs 0.10 (0.071–0.17); brake H12 mass 19 953 Hz pooled 2.9 [1.7, 3.6] vs four lower bounds, median 0.73 (note under Reference B) |
| Ensemble check (across-line relvar ≈ along-f r) | **not testable** | before round 2 all 10 pooled 'statistical' bands were brake-pin bands with no noise reference: the mass sets' 4 read 0.06–0.17 (small perturbations of one structure); the H11 sets' 6 read 1.8–11, each at m ≥ 30, set aside as probably noise (finding 1). Since R67 those 6 and H12 at 39 811 Hz are 'noise'; 3 pooled bands keep a variance m (H12 19 953 and 25 119 Hz 'statistical', 0.064 and 0.17; H22 39 811 Hz 'undecided', 0.15) |
| Beam mostly 'separate' | **miss** | 8 of 72 line-bands 'separate', 52 'empty' (0–1 peak per band) |
| Beam peak count against fitted spacing | **miss** | estimator 1/n 0.43–0.61× the listed spacing at 398–794 Hz, 0.93× at 1995 Hz; in its 8 'separate' line-bands 1/n = band width / (2 or 3 peaks), ∝ f^0.92 over 398–2512 Hz, against f^0.53 for the independent mode list (that trend grades the reference, not the estimator) |
| Brake disc low overlap | **pass** | m median 0.029–0.044 over 11–13 bands per line; the 4 disc bands that read m at the table top (one or two per line) are 'noise' since R67 (before: 0.032–0.049 over 12–14, with those bands at 30) |
| Pin bands above ~2 kHz 'noise' or 'under-resolved' | **partly met since R67 (was a miss)** | 234 line-bands: 180 empty, 24 noise, 14 separate, 12 undecided, 3 statistical, 1 under-resolved; before R67 180 empty, 39 statistical (24 at m ≥ 30), 14 separate, 1 under-resolved, 0 noise. The 15 bands left with a variance m read m 0.57–1.6 ('undecided') and 6.6–11 ('statistical'), none at the table top |
| Instruments against Woodhouse & Langley (2012), ×2 | **miss for m, spacing; mass not shown since R70 (was a miss); pass for Re⟨Y⟩** | violin-like admittance, point values within ×2: m 2/7, spacing 3/7, mass 0/0 (every interval wider than ×4; before R70 3/7), Re⟨Y⟩ 7/7; the paper's value inside our 16–84 % interval: m 3/7, spacing 6/7 (four of the six open above); five of the seven bands are 'undecided'; guitar Re⟨Y⟩ 8/8, Q inside the 24 guitars' spread 4/8 |
| `POINT_FRACTION = 0.9` separates point from transfer | **miss for the brake H11 lines**; pass, without margin, elsewhere | point by name classed point 15/25 with 'auto': instruments 0.93–1.00 and H22 0.91–0.99 (both as 'vel', the type 'auto' picks), H11 0/10 at 0.56–0.62 (as 'acc', where 'auto' falls back); H11 forced to 'vel': 0.59–0.86, at 0.5–8 kHz 0.69–0.96 (1/10 point); H12 classed transfer under every type, 0.48–0.50 as 'acc', 0.16–0.18 as 'vel'; of the lines not named, ruler column 9 (0.910) and beam ch2 (0.872) sit on the edge; `kind_undecided` (R71) flags 2 of the 10 H11 lines, none of the 4 H12 lines, and 19 lines whose kind no name states (none transfer by name); untested beyond the H11 lines, where it catches 2 of 10 |
| α from the fits against 3 | **miss (but uninformative)** | median α_fit 1.55 over 58 transfer lines, 1.29 over 7 point lines; mostly 4–9 modes per line; 2 of 65 intervals reach 3 |
| Timings, native, 1 s | **pass for the default call, miss with band decay** | beam set 0.45 s (to 20 kHz: 0.29 s), with band decay 2.1 s; one 4C6 line 0.012 s; `evidence` 0.001 s |

### Findings on lab data, with causes and proposals

1. **Noise without a reference reads as high overlap.** *Where:* brake pin sets above 2 kHz (24 line-bands 'statistical' at m ≥ 30; pooled pin H11 asym 'statistical' m ≥ 30 at 3981–10 000 Hz), the beam above 3 kHz ('statistical', m ≈ 1, 1/n 28–90 Hz against a mode spacing of ~300 Hz). *Cause:* those files carry no impulse record and no coherence, so the noise gate cannot run; bin-to-bin noise adds variance to |Y|² that the transfer statistic reads as many overlapping modes, and smooth stiffness- or mass-controlled bands with a little ripple read as m at the table top (r small). *Proposals:* (a) without a noise reference, never call a band 'statistical' when m reads at the table top — call it 'noise, or no modes' with that reason; (b) estimate the white-noise share from the correlation itself (the drop between lag 0 and the fitted curve extrapolated to lag 0 is the uncorrelated part), and gate on it as the time-record gate does; (c) in the app, prompt for a time record or coherence when neither is there. *Done (R67), proposal (a):* such a band is now 'noise', reason "noise, no modes, or a high overlap: m reads at the top of the tables (30) and there is no time record or coherence to tell"; its variance reading stays in `m_var`, its headline values are NaN. On these data 38 line-bands moved (brake 32, of which the 24 pin bands above 2 kHz that read m ≥ 30; ruler 4; 3C6 1; cello 1) and 7 pooled bands (pin H11 asym at 501, 3981, 5012, 7943 and 10 000 Hz, H11 sym at 2512 Hz, H12 at 39 811 Hz). A pooled band counts as referenced when any line in it has a time record or coherence. **The beam above 3 kHz is not caught:** it reads m ≈ 1 with an interval, not the table top, so it stays 'statistical' or 'undecided'; (b) is the open proposal that would catch it. The rule's cost: a real overlap that reads at the table top with no reference is now 'noise'. On synthetic transfer data that happens below 30: 3 of 30 seeds at m = 3, R = 10 and 1 of 30 at m = 0.3, R = 10 (a wrong m = 30 reading) now read 'noise', since the transfer statistic reaches the table top by m ≈ 3; hence "a high overlap" in the reason, not "above the tables".
2. **Per-band m (and so n and M) is too uncertain at small R to meet ×2 per band.** *Where:* the violin-like admittance (m 2/7 within ×2 of Fig 6), cellos, keyboard, guitar (single-band masses up to 11–23 kg before round 2). Before round 2, 31/87 'statistical' bands of the instrument and ruler point lines (33/91 over every point line, the brake H22 lines included) have an m interval open below the grid (m_lo = 0). *Cause:* at η ≈ 0.01–0.03 and Δf ≈ 0.6–1.2 Hz a third octave holds only R ≈ 5–15 half-power widths, where the spread of r is wide (Task 5's tables); and 'statistical' was decided on the point estimate. The paper averaged over a fixed 1 kHz band, i.e. R several times larger at the low end. *Proposals:* (a) call a band 'statistical' only when its 16th-percentile m is at least `SEPARATE_M`, otherwise 'undecided' with the interval; (b) offer wider averaging bands (octaves, or a fixed bandwidth like the paper) when R < ~15; (c) show M only where its interval spans less than, say, a factor of 4. *Done (R68–R70), proposals (a) and (c):* a band with a variance m whose 16th percentile is below `SEPARATE_M` is 'undecided', values unchanged, reason "undecided: the overlap's interval reaches below 0.5 (m …, 16–84 % …–…), so the peaks may be separate"; the pooled vote counts it as 'statistical'. 88 of the 158 line-bands with a variance m are 'undecided', among them all 31 instrument and ruler point bands with m_lo = 0 (42/86 of those lines' bands with a variance m). A mass is shown only when its interval is closed and within ×4 (`MASS_MAX_SPREAD`): 98 of the 132 instrument masses are hidden, the 11–23 kg single-band masses with them, and the violin-like admittance shows no mass in its seven compared bands. What is left is not all right: keyboard ch2 shows 10 kg [5.9, 14] in an 'under-resolved' band at 200 Hz, and banjo head ch1 3.1 and 4.8 kg in two 'statistical' bands (other banjo bands 0.008–0.06 kg). Masses in 'separate' bands stay (R77): where they read low the error is in n, which the band's density shows too (finding 22). On synthetic data at R = 10 most bands with a variance m are now 'undecided' (their intervals reach 0). *Still open:* (b), wider bands at small R, which would narrow these intervals.
3. **The default `f_range` floor (3000·Δf) was far too high for real damping; fixed (R57), the top still open.** *Where:* all instrument files (floor 1.8–3.7 kHz): cellos all 'empty' and classed transfer by default; the 4C6 floor of 600 Hz cut out two or three of each file's six fitted modes. *Cause:* the floor assumed η down to 0.001 everywhere; the per-band gate already flags bands narrower than 3 bins. *Changed:* the default now starts at the lower edge of the lowest band holding `MIN_BAND_BINS` bins on the finest line's axis (this report's proposal); the top stays 0.45·fs. In the datasets table the cellos then gave 6 'statistical' bands each by default (cello-1 also 4 'separate' and 2 'under-resolved', cello-2 1 and 4), and the 4C6 files default to 28 Hz, the same range as this report's analysis. Since R67 (round 2) most of those cello bands, which lie above the trustworthy top, read 'noise' at the table top (cello-1 5 and 1 'statistical', cello-2 6), as do 5 of the admittance's and 3 of the keyboard's default-range bands. *Still open:* the default top runs past the instrument FRFs' reliable range (above ~5–10 kHz Re H changes sign), so 'auto' finds no type there, falls back to 'acc', and four lines that are point by name read 'transfer' by default: both cellos (0.31, 0.26), the unnamed admittance (0.18) and one keyboard line (0.22). With `fallback_type='vel'` they read 0.70–0.90, still under `POINT_FRACTION`. Under the old default the admittance and that keyboard line read point, but as 'dsp' (0.99), from the top of the axis alone. So the instruments' kind is still a miss by default: a caller has to pass `f_range` (TODO, "Overlap core follow-ups"). The bands' own regimes over the analysis range did not move.
4. **The brake pin H11 lines are classed transfer, whatever the type or range.** *Where:* the two H11 sets, 10 lines, point by name (threshold section, "The kind with the type forced"). *Numbers:* 'auto' resolves 'acc' for them and reads 0.56–0.62 over the analysis range and 0.30–0.43 at 0.5–8 kHz (9 of 10 lines as 'acc'); forced to 'vel' (the type the sym set's fits support; the asym set's fits are split) they read 0.59–0.86 and 0.69–0.96, and 1 of 10 is classed point. The H12 lines, transfer by name, read 0.48–0.50 as 'acc' but 0.16–0.18 as 'vel'. *Cause:* two parts, only one established. The type is the larger part: as 'acc' the H11 vote sits near one half, and 'auto' never reaches 'vel' because it suggests a type only when one makes Re Y one-signed on 0.9 of the bins (finding 5). But with 'vel' the fraction still misses 0.9 over the analysis range, so Re Y of these lines changes sign on 14–41 % of the bins even then; why is not established from these data (a drive and response not quite collocated, or a type that changes across the range, would each do it). An earlier version of this report blamed bin weighting (a noisy top decade diluting the vote); that is withdrawn: with 'auto' the 0.5–8 kHz fraction is lower, not higher. *Proposals:* (a) let the user state point or transfer (the app knows which channel is the drive); (b) report a line whose fraction lies between ~0.6 and 0.9 (or 0.1 and ~0.4) as 'kind undecided', with the fraction, rather than 'transfer'; (c) settle the type before the kind vote (finding 5). *Done (R71), proposal (b):* with `frf_kind='auto'`, a line read as transfer with a fraction of at least 0.6 or at most 0.4 gets `kind_undecided` True, still computed as transfer, and its `mass_reason` names the fraction and says to pass `frf_kind='point'` for a point FRF. On these data it flags 21 of 104 lines but only 2 of the 10 H11 lines (asym ch3 0.60, ch4 0.62): the other eight read 0.56–0.59, inside 0.4–0.6. No H12 line (transfer by name) is flagged. The other 19 flagged lines are lines whose kind no name states, none transfer by name: 12 of the 56 4C6 lines (0.16–0.40 and 0.61–0.78) and the three 3C6 lines (0.24, 0.70, 0.72), whose files do not say which line, if any, is a point FRF; beam ch2 (0.87), on the point edge; brake disc ch0 and ch2 (0.37, 0.80); ruler ch4 (0.60). The disc's pattern suggests some flagged lines may be point FRFs that the flag rightly caught: its three lines read 0.37, 0.495 and 0.80, one at one half and two away from it, as in the pin sets, whose H12 lines read 0.48–0.50 and whose point lines read away from one half (H11 0.56–0.62, H22 0.91–0.99). So the flag is untested beyond the H11 lines, where it catches 2 of 10. *Still open:* (a) and (c), stating the kind and the type (TODO, "Overlap core follow-ups").
5. **'auto' falls back to 'acc' for every transfer FRF.** *Where:* the brake disc (fits 14° as 'vel' against 82° as 'acc'), the brake H11 sym set (9° against 34°), three of the four H12 lines, the 3C6 files (20° against 69–71°); the H11 asym set is split (vel 2, acc 3; 30° against 31°), and the one fitted H22 line leans 'acc' (32° against 50°). *Cause:* `suggest_measurement_type` names a type only when one makes Re Y one-signed on 0.9 of the bins, which a transfer FRF never does. The type changes the mobility by iω across each band, so r, the kind vote (finding 4) and the mass all move. *Proposal:* suggest the type of a transfer FRF from the modal phase of its strongest peaks (the method of `fit_type` in the script), and say so in `suggested_type`'s reason; or ask the user. *Changed (R58):* `estimate_overlap(..., fallback_type='acc')` names the fallback and records it in `settings['fallback_type']`, so a caller that knows the type (the app's Fit card) can pass it. 'auto' still suggests no type for a transfer FRF, so the proposal stands; this report keeps the default 'acc', and no number above moved.
6. **One-peak bands are 'empty', and the beam's 'separate' bands do not follow its spacing.** *Where:* beam (52/72 'empty'), pins. *Cause:* `MIN_PEAKS = 2`. With fewer than ~3 modes per band the count is integer-quantised: in each of the beam's 8 'separate' line-bands 1/n is the band width over 2 or 3 counted peaks (398 Hz: 92 Hz / 2 = 46 Hz), so it scales as the band width (f^0.92 over 398–2512 Hz) rather than as the beam's spacing (f^0.53), and keeping only the bands that reach two peaks reads the spacing short (0.43–0.61× the listed spacing at 398–794 Hz, 0.93× at 1995 Hz). At 398 and 631 Hz the estimator counted 2 peaks where the independent list has 1 mode. *Proposal:* for sparse lines, take n from the spacing of consecutive peaks across band edges (assign each gap to the band of its midpoint); call a one-peak band 'separate' with that n, and keep 'empty' for zero peaks.
7. **Band decay is slow.** 2.1 s on the beam set. *Cause:* the impulse response is rebuilt on the whole 0–50 kHz grid. *Proposal:* build it only up to the top of `f_range` (decimate), and keep band decay opt-in.
8. **A constant fill read as data; fixed (R59).** *Minimal repro:* the beam's ch0 holds the constant −1 + 0j from 5 kHz to the end of the axis; in the old default range (572 Hz–45 kHz) the fill was most of the bins, so 'auto' resolved 'vel' (Re H one-signed), Re Y = −1 voted negative, and the line was classed point with its polarity flipped (fraction 0.05) and every band 'empty'. *Changed:* a run of at least `CONSTANT_RUN_BINS` = 100 identical complex values is NaN before the type and kind votes and every band statistic, and a band that loses bins says so ("3268 bins dropped: constant values (a fill), not data"). In the new default range (28 Hz–45 kHz) beam ch0 reads transfer at 0.49 as 'acc', like ch1 (0.495), and its ten bands from 5012 Hz up are 'empty' with that note. This report still caps the line below the fill for its analysis range, so the analysis-range numbers did not move. A fill shorter than 100 bins still reads as data.
9. **'statistical' bands carried an empty `reason`; fixed (R55).** Each now says where m comes from ("m from the variance of Re Y" on a point line, "of |Y|^2" on a transfer line, "from the median over the lines of the variance" when pooled), adds "a lower bound" when the statistic reaches the flat part of the calibration curve, and carries the caution of finding 18 near the resolution limit. On the lab data all 2313 line-bands now carry a reason, the 196 then 'statistical' ones included (since round 2: 70 'statistical', 88 'undecided', and 38 read 'noise' at the table top, each with its reason).
10. **η in 'statistical' and 'undecided' bands is unchecked by fits** and reads 1.70× the band decay (16–84 % 1.04–4.92, 89 bands; 1.37× over the 38 'statistical', 1.93× over the 51 'undecided'; before round 2 1.70× (1.03–4.96) over 98 'statistical'). With the decay 0.74× the fits in 'separate' bands, that suggests η about 25 % high with a long upper tail, consistent with the synthetic finding that 'statistical' η at small R rests on opposite biases cancelling (finding 13). *Proposal:* in the next lab round, fit a few modes in m ≈ 0.5–1 bands by hand to close this.
11. **α_fit reads 1.1–2.9, mostly well below 3,** on lines with 4–34 fitted modes: median 1.55 over 58 transfer lines and 1.29 over 7 point lines; only two lines' intervals reach 3, the brake disc ch2 at 2.92 [2.2, 3.09] (33 modes) and the banjo head ch3 at 2.42 [1.72, 3.35] (7 modes). *Cause:* the fitted modes are the prominent ones (prominence gate, fit acceptance), which truncates the distribution of a·cos φ and biases the ratio low; with ≤ 9 modes the ratio is biased low anyway. *Proposal:* keep α = 3; do not use α_fit to rescale; revisit with the mode-shape table axis (TODO item 5).

### Carried from the synthetic work (Tasks 1–11)

12. **Synthetic acceptance passes, with thin margins in places** (quoted above): pooled coverage point 169/228 = 0.741, transfer 70/87 = 0.805 (72/90 = 0.800 before round 2), sin·sin 65/86 = 0.756 against 0.70. Three non-strict xfails: η median at point m = 10, R = 10, 12 bins reads 1.191 (−0.2σ), 1.076 over 200 seeds; added in round 2 (R75), η median at transfer m = 0.3, R = 10 reads 0.842 over 17 seeds (−0.2σ), 0.877 over 126 of 200 seeds, because R67 moved seed 16 (a wrong m = 30 reading at m_true 0.30) to 'noise' and its η left the median; and, added after the final review, the near-limit caution, carried by 13 of 14 seeds with a variance m (finding 18). Since round 2 the seed minimum counts seeds with a variance m, 'statistical' or 'undecided' (R74): at R = 10 only 1–8 of 30 seeds are 'statistical', the rest of the 14–25 being 'undecided'. Zero-margin passes: point m = 1, R = 100 gross coverage 14/28 = 0.50 exactly (0.62 over 200 seeds); the η row 13 at +0.0σ. Row 19's 'statistical' count, 14 against a limit of 15 before round 2, is now 2 (12 'undecided').
13. **The η median at R = 10 rests on opposite regime biases cancelling:** 'statistical' seeds read low (transfer m = 1: 0.837 over 200 seeds), 'separate' and 'under-resolved' seeds read about 2× high.
14. **Transfer m is a lower bound by m ≈ 3:** m reads 0.29× at R = 10 and 0.63× at R = 100 for m = 3. The transfer statistic loses its sensitivity there, so the headline of a transfer line is a lower bound.
15. **R = 1000 is at the tables' edge:** at m = 1, R = 1000 about half the seeds leave the tables and fall back to 'separate' (14/30). TODO item 3.
16. **Route 3 cannot be told apart from route 2 on matching data:** m_reim and m_var agree to about 1 % with intervals of about ±25 % (100 % overlap in every point case), so it adds no independent check there.
17. **sin·sin shapes (α = 2.25) read m high at m = 10:** +15 % over 30 seeds (1.148), +23 % over 200 seeds (1.226–1.231), coverage 0.65–0.66. The tables are Gaussian-shape tables, so a shapes axis is needed, not conditional (TODO item 5).
18. **The resolution gate judges the raw width (R45 → R50), and now flags 'statistical' bands near the limit (R56).** Judging the corrected width let 5–15 % of unresolved bands at ~1.5 bins per width go 'statistical' with η 2–4.7× the truth, so the gate went back to the raw width. Its cost: at R ≈ 10 the raw width under-reads (~0.35 of the true width), so a heavily damped band needs ~9+ bins per width before it counts as resolved; at 6 bins, R = 10, 173/200 seeds are 'under-resolved' and 6/200 still go 'statistical' at η ~1.7×. The final review's probe (20 seeds, matching model, 3150 Hz band; η/η_true over the 'statistical' seeds) shows the bands that pass the gate are those whose raw width fluctuated high, and the tables then read η about 1.5–3× high: point m = 3, R = 30 at 6 bins per width, 8/20 'statistical' at a median 1.62; at 3 bins 2/20 at 3.14; point m = 1, R = 100 at 3 bins 3/20 at 1.79; transfer m = 3, R = 30 at 6 bins 8/20 at 1.45; at 12 or 30 bins 18/20 at 0.99–1.01. *Changed:* a 'statistical' band whose raw half-width is under `HW_GEN` = 6 bins keeps its values, and its reason says it is near the resolution limit and the loss factor may read high (not reclassified: 'under-resolved' would read n from peaks that merge at m = 3). The new acceptance case (point m = 3, R = 30, 6 bins, 30 seeds) reads 14 seeds with a variance m (12 'statistical', 2 'undecided' since round 2) at a median 1.456; 13 carry the caution, and seed 5 (raw 6.11 bins, η 3.06×) does not, so "every such seed is cautioned" is a non-strict xfail. A raw-width threshold high enough to catch that seed would flag most well-resolved bands too (at 12 bins the raw half-widths span 4.3–12.2), and the caution also fires on good low-R bands, where the raw width under-reads. On the lab data the caution marked 36 of the 196 'statistical' line-bands (12 of the 84 in the instrument files); since round 2 it marks 24 of the 158 line-bands with a variance m (12 of 83 in the instrument files), the table-top bands now being 'noise' with a reason of their own. The gate itself behaved well (criteria table): no band with a fitted width under 3 bins got through, and only 4 % of line-bands were 'under-resolved'. A resolution axis in the tables would let the gate judge the true width (TODO item 4).
19. **Pooling deviates from the spec (ruling R40).** The spec says the pooled r is a mean over lines; the code takes the **median** over lines, because the tables are median curves and the transfer r is heavy-tailed. **Pooled intervals (R41, R42):** the bootstrap holds w and R fixed (a full refit per draw would add 3.24 s against a 2 s budget), so the pooled η interval is the single-fit table interval and is over-wide (29–30/30 coverage), and the pooled m interval leaves out the η uncertainty (coverage 22/36 transfer, 24/36 point). The brake H12 mass set shows it on lab data: at 19 953 Hz the pooled interval [1.7, 3.6] is held at a pooled η of 0.027 against the lines' 0.022 (note under Reference B).
20. **Earlier biases still standing:** n reads low, median n/n_true 0.80 (16–84 % 0.36–1.56) (Task 7); 9 % of bands read η/η_true > 2 from outliers of the raw width fit (Task 6); the peak count undercounts by ~16 % at m ≈ 0.12, where weak modes fall below the prominence (Tasks 1–3); the tables' median r spread falls only as R^−0.26, and the noise criterion R22 was used to judge the shipped tables (Task 5); η_decay reads ~11 % low on synthetic data (0.00888 against 0.01) (Task 10) — and 26 % low against the fits on the lab data (0.74×).
21. **Wrong-model bias:** random (Poisson) spacing read with the default GOE tables gives m 25–35 % low (table above); nothing in an FRF says which applies.
22. **Masses in 'separate' bands near a true m of about 1 read low, because n does (R77).** On the canonical calibrated synthetic point FRF (n 0.1 /Hz, η 0.01, M 3 kg, seeds 1 and 2), the masses that the ×4 rule leaves are in 'separate' bands near 1000 Hz, where the true m is about 1: the variance reads m below 0.5 there and only 3–6 peaks are counted for about 23 modes, so n reads 0.13–0.26 of the truth, while Re⟨Y⟩ is fine (0.7–1.5 of expected). The error is in n (the low n of finding 20), and the same n shows as the band's density, so hiding only the mass would hide the symptom; the masses stay. *Proposal:* look at the n route in 'separate' bands where the peaks merge and the variance reads low (TODO, "Overlap core follow-ups").

### Bugs

- Finding 8 (constant fill read as data) was the only behaviour that looked like a bug rather than a design limit; it is fixed (R59).
- No exception on any of the 104 lines, nor in pooling.
<!-- /hand:findings -->

## Figures, one per file

Five panels on a shared log-frequency axis: |Y| (dB, mobility) with the band means of the direct field; η (● correlation, faded where under-resolved, ○ band decay where trusted, × fitted modes); m (● variance with 16–84 % whiskers, ○ Re+Im, × peaks or fit, ^ a lower bound, dashed m = 1); spacing 1/n (● variance, ○ Re+Im, × peaks, + fitted modes); M (kg). Bands shaded by regime.

- 3C6 p2 noise 2s: ![3C6 p2 noise 2s](overlap/figures/overlap-3c6-p2-noise-2s.png)
- 3C6 p2 noise 30s: ![3C6 p2 noise 30s](overlap/figures/overlap-3c6-p2-noise-30s.png)
- 3C6 p3 impulse: ![3C6 p3 impulse](overlap/figures/overlap-3c6-p3-impulse.png)
- 4C6 plate: ![4C6 plate](overlap/figures/overlap-4c6-plate.png)
- beam: ![beam](overlap/figures/overlap-beam.png)
- brake disc 2x2: ![brake disc 2x2](overlap/figures/overlap-brake-disc-2x2.png)
- brake pin H11 asym variation: ![brake pin H11 asym variation](overlap/figures/overlap-brake-pin-h11-asym-variation.png)
- brake pin H11 sym variation: ![brake pin H11 sym variation](overlap/figures/overlap-brake-pin-h11-sym-variation.png)
- brake pin H12 mass: ![brake pin H12 mass](overlap/figures/overlap-brake-pin-h12-mass.png)
- brake pin H22 sym mass variation: ![brake pin H22 sym mass variation](overlap/figures/overlap-brake-pin-h22-sym-mass-variation.png)
- keyboard admittance: ![keyboard admittance](overlap/figures/overlap-keyboard-admittance.png)
- banjo head: ![banjo head](overlap/figures/overlap-banjo-head.png)
- cello-1: ![cello-1](overlap/figures/overlap-cello-1.png)
- cello-2: ![cello-2](overlap/figures/overlap-cello-2.png)
- admittance: ![admittance](overlap/figures/overlap-admittance.png)
- guitar: ![guitar](overlap/figures/overlap-guitar.png)
- ruler grid acc: ![ruler grid acc](overlap/figures/overlap-ruler-grid-acc.png)
- 4C6 6modes: ![4C6 6modes](overlap/figures/overlap-4c6-6modes.png)
- 4C6 modal fit: ![4C6 modal fit](overlap/figures/overlap-4c6-modal-fit.png)
