"""Validate the experimental ``pydvma.overlap`` estimator on measured FRFs.

Runs ``overlap.estimate_overlap`` on every ``.mat``, ``.npy`` and ``.dvma``
file under the data folders given on the command line, fits the counted
peaks of the low-overlap bands as a reference, and writes a markdown report
with one five-panel figure per file plus a few summary figures.

    python dev/overlap/validate.py --data DIR [--data DIR ...] --out REPORT.md
        [--figures DIR]

Nothing identifying is written: the data folders and file names never reach
the report, the figures or the figure file names. Each file is labelled from
a whitelist of generic words in its file name and folders (``LABEL_WORDS``,
``FOLDER_WORDS``); every other word is dropped, and an index keeps labels
unique. The label -> file mapping is printed to stdout only.

Sections of an existing report between ``<!-- hand:NAME -->`` and
``<!-- /hand:NAME -->`` are written by hand (the summary, the synthetic
acceptance quote, the findings) and are kept on a rerun.

Per line (one FRF column):

1. ``estimate_overlap`` with ``measurement_type='auto'``, ``frf_kind='auto'``,
   third-octave bands and ``band_decay=True``, over the analysis range
   (``analysis_range``); the linked time record when the file has one and it
   is an impulse test; the file's ModalData when it carries one.
2. Reference A where the file carries no fit: every counted peak of the
   'separate' and 'under-resolved' bands is fitted with
   ``modal.modal_fit_single_channel`` over ``fp -/+ max(5*w, 5*df)``
   (``w`` the band's correlation half-width), as the measured-as type the
   fits support (``fit_type``: 'acc' or 'vel', whichever gives the smaller
   median phase on the strongest peaks). Fits with ``|phase| < 30`` degrees,
   ``0 < zeta < 0.5``, ``fn`` inside the window, the half-power half-width
   inside half the window and a relative residual of at most 0.3 are kept as
   a one-channel ModalData, and the line is estimated again with it.

Reference A is independent of the estimator only where the file carries its
own fit (source 'file'). The peak fits (source 'peaks') are partly circular:
the peaks fitted are the estimator's own counted peaks, their windows are
five of its correlation half-widths, the width check rejects a fit wider than
half that window, and only the bands it calls 'separate' or 'under-resolved'
are fitted, so an unresolved band read as 'statistical' or 'undecided' cannot
show up as a miss. The report gives the two sources apart.

Wherever the estimator's ``m``, ``n``, ``M`` or ``eta`` is compared with a
reference, the bands with a variance ``m`` count: 'statistical' or
'undecided' (``VARIANCE``; an 'undecided' band is a 'statistical' one whose
16-84 % interval reaches below ``SEPARATE_M``, with the same values).

The default range of ``estimate_overlap`` is also run on every line (no
decay, no fit), for the datasets table. The lines whose kind the file name
states are also run with the measured-as type forced to 'acc' and to 'vel',
over the analysis range and over 0.5–8 kHz, for the threshold section
(``kind_variants``).
"""
import argparse
import collections
import contextlib
import io
import math
import os
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))     # this checkout's estimator

import pydvma as dvma                                       # noqa: E402
from pydvma import modal                                    # noqa: E402
from pydvma import overlap as ov                            # noqa: E402
from pydvma.datastructure import ModalData                  # noqa: E402
from pydvma._overlap_stats import (PEAK_MIN_WIDTH_FRACTION,  # noqa: E402
                                   PEAK_PROMINENCE, to_mobility)

# --- labels -----------------------------------------------------------------

LABEL_WORDS = {
    'cello': 'cello', 'guitar': 'guitar',
    'clav': 'keyboard', 'clavichord': 'keyboard', 'spinet': 'keyboard', 'harp': 'keyboard',
    'harps': 'keyboard', 'harpsichord': 'keyboard',
    'banjo': 'banjo head', 'head': 'banjo head',
    'ruler': 'ruler', 'grid': 'grid', 'acc': 'acc', 'beam': 'beam', 'plate': 'plate',
    'disc': 'disc', '2x2': '2x2', 'pin': 'pin', 'h11': 'H11', 'h12': 'H12', 'h22': 'H22',
    'sym': 'sym', 'asym': 'asym', 'mass': 'mass', 'pmass': 'mass', 'variation': 'variation',
    'noise': 'noise', 'impulse': 'impulse', '2s': '2s', '30s': '30s', 'p2': 'p2', 'p3': 'p3',
    '3c6': '3C6', '4c6': '4C6', '6modes': '6modes', 'modal': 'modal', 'fit': 'fit',
    'admittance': 'admittance',
}
"""Words of a file name that go into its label, and the label word."""

FOLDER_WORDS = {'beam': 'beam', 'brake': 'brake', '3c6': '3C6', '4c6': '4C6'}
"""Words of a folder name that go into the labels of its files."""

GENERIC_WORDS = frozenset({
    'cal', 'comp', 'ave', 'data', 'with', 'tf', 'multi', 'channel', 'set', 'gset', 'lab',
    'test', 'rig', 'testrig', 'done', 'examples', 'problems', 'complete', 'tweaked', 'modes',
    'g', 'v'})
"""Generic words of the file and folder names that are dropped from labels."""

CALIBRATED = ('cal', 'comp')
"""File-name words that mark a calibrated admittance (also a word ending in 'cal')."""

INSTRUMENTS = ('keyboard', 'cello', 'guitar', 'banjo head', 'admittance')
"""Label words of the instrument admittances."""

# Upper end of the analysis range, read by eye from |H| and the signs of Re H
# and Im H: where a point FRF stops being one-signed, or |H| turns into a
# noise floor. First match wins; others run to 0.45*fs.
UPPER_HZ = (('keyboard', 5000.0), ('banjo head', 10000.0), ('cello', 10000.0),
            ('admittance', 5000.0), ('ruler', 5000.0), ('beam', 10000.0))

# Reference values from Woodhouse & Langley (2012), at third-octave centres.
# Violin: the test violin, Fig 6 (m, Eq 19 solid line), Fig 7 (mean spacing,
# Hz) and Fig 8 (mass, kg); Fig 17b (six violins, m range: the lowest and the
# highest curve at the centre). Fig 6 (500-3150 Hz) and Fig 17b were read off
# the figures' pixels (the coloured curve pixels in the columns either side of
# the centre, on axes calibrated from the tick marks); Fig 6 at 4000 Hz (off
# the top of the plotted range there), Figs 7, 8 and the guitar values by eye.
# Guitar: Fig 16c (Re<Y>, (m/s)/N, solid and dashed lines) and Fig 13c (Q of
# 24 guitars, central range).
WL_VIOLIN = {  # fc: (m Fig 6, spacing Fig 7, mass Fig 8, m range Fig 17b)
    500: (0.32, 52, 0.40, (0.34, 0.41)), 630: (0.42, 41, 0.38, (0.29, 0.42)),
    800: (0.5, 90, 0.18, (0.32, 0.56)), 1000: (0.68, 30, 0.42, (0.27, 0.78)),
    1250: (1.2, 35, 0.40, (0.46, 1.4)), 1600: (1.9, 22, 0.31, (1.25, 3.2)),
    2000: (4.6, 9, 0.75, (1.6, 3.5)), 2500: (2.9, 15, 0.30, (1.0, 2.5)),
    3150: (4.0, 15, 0.70, (0.5, 2.1)), 4000: (6.0, 13, 1.3, (1.8, 3.9)),
}
WL_GUITAR_REY = {500: (0.0088, 0.0078), 1000: (0.0075, 0.0073), 2000: (0.0063, 0.0065),
                 2500: (0.0058, 0.0068), 3150: (0.0015, 0.0045), 4000: (0.0012, 0.0037)}
WL_GUITAR_Q = {250: (27, 100), 500: (40, 100), 1000: (45, 75), 2000: (30, 80), 4000: (25, 70)}
WL_VIOLIN_REY = {500: 0.015, 1600: 0.04, 2500: 0.05, 4000: 0.015}   # Fig 5, the test violin

REGIME_SHADE = {'undecided': ('none', 1.0, '..'), 'separate': ('#9ab', 0.14, None),
                'under-resolved': ('none', 1.0, '///'), 'empty': ('#888', 0.25, None),
                'noise': ('#e8a33d', 0.30, None)}
VARIANCE = ('statistical', 'undecided')
"""The regimes whose bands carry a variance ``m`` (the same estimate; 'undecided'
when its interval reaches below ``SEPARATE_M``): every comparison of ``m``, ``n``,
``M`` or ``eta`` with a reference uses both."""
TOP_NOISE = 'noise, no modes, or a high overlap'
"""How the reason of a band read 'noise' at the top of the tables with no noise
reference starts (``overlap._settle``)."""
INK = '#222222'
MAX_FIT_PHASE = 30.0
FIT_HALF_WIDTHS = 5.0
MAX_FIT_RESIDUAL = 0.3
FIT_TYPE_PEAKS = 8


def words(name):
    """Lower-case words of a file or folder name: runs of letters and digits."""
    return [t.lower() for t in re.split(r'[^A-Za-z0-9]+', name) if t]


def _label_word(tok):
    """The label word of one name word, trying it bare and without trailing digits."""
    return LABEL_WORDS.get(tok) or LABEL_WORDS.get(re.sub(r'\d+$', '', tok))


def describe(path, root):
    """``(label, calibrated)`` of a data file, from whitelisted words only."""
    rel = Path(path).resolve().relative_to(Path(root).resolve())
    out = []
    for part in [Path(root).resolve().name, *rel.parts[:-1]]:
        for tok in words(part):
            if tok in FOLDER_WORDS and FOLDER_WORDS[tok] not in out:
                out.append(FOLDER_WORDS[tok])
    toks = words(Path(path).stem)
    for tok in toks:
        w = _label_word(tok)
        if w and w not in out:
            out.append(w)
    calibrated = any(t in CALIBRATED or t.endswith('cal') for t in toks)
    if calibrated and not any(w in INSTRUMENTS for w in out):
        out.append('admittance')
    return ' '.join(out) or 'dataset', calibrated


def discover(roots):
    """Data files under ``roots``: ``[(path, label, calibrated)]``, labels made unique."""
    found = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith('.'))
            for name in sorted(filenames):
                if name.startswith('.') or not name.lower().endswith(('.mat', '.npy', '.dvma')):
                    continue
                path = os.path.join(dirpath, name)
                found.append((path, *describe(path, root)))
    counts = collections.Counter(label for _, label, _ in found)
    seen = collections.Counter()
    out = []
    for path, label, cal in found:
        if counts[label] > 1:
            seen[label] += 1
            label = f'{label}-{seen[label]}'
        out.append((path, label, cal))
    return out


def slug(label):
    """A file-name form of a label."""
    return re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')


# --- loading and lines ---------------------------------------------------------

def load(path):
    """``pydvma.load_data`` with its printing and warnings silenced."""
    with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return dvma.load_data(path)


def impulse_record(td, tf):
    """True when the time record's force column looks like an impulse test.

    The force is ``tf.settings.ch_in`` (0 without it); an impulse puts at
    least half its energy in the loudest 1 % of samples. A noise-excited
    record's tail is response, not noise, so it cannot be the noise gate.
    """
    s = getattr(tf, 'settings', None)
    ch_in = getattr(s, 'ch_in', None) if s is not None else None
    x = np.asarray(td.time_data, dtype=float).reshape(len(td.time_data), -1)
    e = np.sort(x[:, 0 if ch_in is None else int(ch_in)] ** 2)[::-1]
    return e.sum() > 0 and e[:max(1, e.size // 100)].sum() / e.sum() >= 0.5


def fill_start(f, H):
    """The frequency where a constant fill at the end of ``H`` starts, or None.

    A run of at least 100 identical complex values at the top of the axis is a
    placeholder, not a measurement.
    """
    last = H[-1]
    same = np.flatnonzero(H != last)
    start = same[-1] + 1 if same.size else 0
    return float(f[start]) if H.size - start >= 100 else None


def analysis_range(label, f, H):
    """``(f_lo, f_hi, note)`` of a line's analysis range.

    ``f_lo``: the lowest third-octave band holding ``MIN_BAND_BINS`` bins
    (``32*df/(2**(1/6) - 2**(-1/6))``), at least 20 Hz. ``f_hi``: the dataset's
    entry in ``UPPER_HZ``, else ``0.45*fs``, and below a constant fill.
    """
    df = float(f[1] - f[0])
    lo = max(20.0, ov.MIN_BAND_BINS * df / (2 ** (1 / 6) - 2 ** (-1 / 6)))
    hi = 0.45 * 2 * float(f[-1])
    note = ''
    for key, top in UPPER_HZ:
        if key in label:
            hi = min(hi, top)
            break
    fill = fill_start(f, H)
    if fill is not None and fill < hi:
        hi = fill / 1.05
        note = f'constant fill from {fill:.0f} Hz'
    return lo, hi, note


def build_lines(dset, label, calibrated):
    """The lines of a DataSet: dicts with the TfData, column, name, time record and fit."""
    tds = list(dset.time_data_list)
    by_id = {str(td.unique_id): td for td in tds}
    md = dset.modal_data_list[0] if len(dset.modal_data_list) else None
    md_links = [str(x) for x in md.id_link] if md is not None and isinstance(md.id_link, list) else []
    tfs = list(dset.tf_data_list)
    lines = []
    for i, tf in enumerate(tfs):
        H = np.asarray(tf.tf_data)
        H = H.reshape(len(H), -1)
        if calibrated:
            tf.units = ['(m/s)/N'] * H.shape[1]
        td = by_id.get(str(tf.id_link))
        if td is None and len(tds) == len(tfs):
            td = tds[i]
        for ch in range(H.shape[1]):
            name = f'ch{ch}' if H.shape[1] > 1 else (f'line {i}' if len(tfs) > 1 else 'line')
            mc = md_links.index(str(tf.id_link)) if str(tf.id_link) in md_links else None
            use_td = td if (td is not None and impulse_record(td, tf)) else None
            lines.append({'tf': tf, 'ch': ch, 'name': name, 'td': use_td,
                          'td_note': '' if td is None else ('impulse' if use_td is not None
                                                            else 'noise-excited'),
                          'md': md if mc is not None else None, 'mc': mc})
    return lines


# --- estimation ------------------------------------------------------------------

def estimate(line, f_range, *, band_decay=True, modal_data=None, modal_channel=None):
    """``estimate_overlap`` on one line with the validation's settings."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return ov.estimate_overlap(line['tf'], line['ch'], measurement_type='auto',
                                   frf_kind='auto', bands='third-octave', f_range=f_range,
                                   band_decay=band_decay, time_data=line['td'],
                                   modal_data=modal_data, modal_channel=modal_channel)


def _candidates(res, line):
    """``[(fp, half)]``: every counted peak of the 'separate' and 'under-resolved'
    bands with its fit half-window ``max(FIT_HALF_WIDTHS*w, 5*df)``."""
    L = res.lines[0]
    f = np.asarray(line['tf'].freq_axis, dtype=float)
    df = float(f[1] - f[0])
    out = []
    for k, regime in enumerate(L.regime):
        if regime not in ('separate', 'under-resolved'):
            continue
        ev = ov.evidence(res, k, 0)
        w = ev['w_hz']
        if np.isfinite(w):
            out += [(float(fp), max(FIT_HALF_WIDTHS * w, 5 * df)) for fp in ev['f'][ev['peaks']]]
    return out


def _fit_one(tf, ch, fp, half, mt):
    """One ``modal_fit_single_channel`` over ``fp -/+ half``: ``(x, relative residual)``."""
    f = np.asarray(tf.freq_axis, dtype=float)
    with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
        warnings.simplefilter('ignore')
        r = modal.modal_fit_single_channel(tf, [fp - half, fp + half], ch, mt)
        sel = (f > fp - half) & (f < fp + half)
        G = np.asarray(tf.tf_data).reshape(len(f), -1)[sel, ch]
        model = modal.f_TF(r.x, f[sel], mt)
    return np.asarray(r.x, dtype=float), float(np.linalg.norm(model - G) / np.linalg.norm(G))


def fit_type(tf, ch, cands, n=FIT_TYPE_PEAKS):
    """The measured-as type the peak fits support: ``(type, median |phase| acc, vel)``.

    The ``n`` strongest candidate peaks are fitted as 'acc' and as 'vel'; the
    type with the smaller median modal-constant phase wins. 'dsp' is not tried:
    it differs from 'acc' by -omega**2, a sign the signed modal constant
    absorbs, so its phases match 'acc'.
    """
    f = np.asarray(tf.freq_axis, dtype=float)
    H = np.asarray(tf.tf_data).reshape(len(f), -1)[:, ch]
    strongest = sorted(cands, key=lambda c: -abs(H[np.argmin(np.abs(f - c[0]))]))[:n]
    med = {}
    for mt in ('acc', 'vel'):
        ph = []
        for fp, half in strongest:
            try:
                ph.append(abs(math.degrees(_fit_one(tf, ch, fp, half, mt)[0][3])))
            except Exception:                      # noqa: BLE001 - a failed fit says nothing
                pass
        med[mt] = float(np.median(ph)) if ph else float('nan')
    best = 'vel' if med['vel'] < med['acc'] else 'acc'
    return best, med['acc'], med['vel']


def fit_peaks(res, line):
    """Reference A: fit every counted peak of the 'separate' and 'under-resolved' bands.

    Each peak is fitted over ``fp -/+ max(5*w, 5*df)`` as the type the fits
    support (``fit_type``). A fit is kept when ``|phase| < MAX_FIT_PHASE``,
    ``0 < zeta < 0.5``, ``fn`` lies inside the window, the half-power half-width
    ``zeta*fn`` is at most half the window, and the relative residual is at most
    ``MAX_FIT_RESIDUAL``. Returns ``(ModalData or None, counts, type info)``,
    counts a Counter of kept and rejected fits by reason.
    """
    tf, ch = line['tf'], line['ch']
    f = np.asarray(tf.freq_axis, dtype=float)
    df = float(f[1] - f[0])
    cands = _candidates(res, line)
    counts = collections.Counter()
    if not cands:
        return None, counts, None
    mt, ph_acc, ph_vel = fit_type(tf, ch, cands)
    md = None
    for fp, half in cands:
        lo, hi = fp - half, fp + half
        try:
            x, resid = _fit_one(tf, ch, fp, half, mt)
        except Exception:                          # noqa: BLE001 - a failed fit is a rejected fit
            counts['failed'] += 1
            continue
        fn, zn, _, pn = x[:4]
        if abs(math.degrees(pn)) >= MAX_FIT_PHASE:
            counts['phase'] += 1
        elif not 0 < zn < 0.5:
            counts['damping'] += 1
        elif not lo + df < fn < hi - df:
            counts['edge'] += 1
        elif zn * fn > half / 2:
            counts['width'] += 1
        elif resid > MAX_FIT_RESIDUAL:
            counts['residual'] += 1
        else:
            counts['kept'] += 1
            if md is None:
                md = ModalData()
            md.add_mode(x)
    return md, counts, (mt, ph_acc, ph_vel)


def run_file(path, label, calibrated):
    """Every estimate of one file: a dict for the report and the figures."""
    t0 = time.perf_counter()
    dset = load(path)
    lines = build_lines(dset, label, calibrated)
    out = {'label': label, 'calibrated': calibrated, 'lines': [], 'fs': None}
    for line in lines:
        tf, ch = line['tf'], line['ch']
        f = np.asarray(tf.freq_axis, dtype=float)
        H = np.asarray(tf.tf_data).reshape(len(f), -1)[:, ch]
        out['fs'] = 2 * float(f[-1])
        lo, hi, note = analysis_range(label, f, H)
        default = estimate(line, None, band_decay=False)
        first = estimate(line, (lo, hi), modal_data=line['md'], modal_channel=line['mc'])
        fits = fit_info = None
        if line['md'] is None:
            md, fits, fit_info = fit_peaks(first, line)
            final = estimate(line, (lo, hi), modal_data=md, modal_channel=0) if md else first
        else:
            md, final = line['md'], first
        fit_fn = (np.sort(np.atleast_1d(np.asarray(md.fn, dtype=float)))
                  if md is not None and np.size(md.fn) else None)
        out['lines'].append({'name': line['name'], 'tf': tf, 'ch': ch, 'td': line['td'],
                             'td_note': line['td_note'], 'range': (lo, hi), 'range_note': note,
                             'df': float(f[1] - f[0]), 'default': default, 'res': final,
                             'fits': fits, 'fit_fn': fit_fn, 'fit_info': fit_info,
                             'fit_source': 'file' if line['md'] is not None
                             else ('peaks' if fits and fits['kept'] else '')})
    out['pooled'] = pool_file(out)
    out['seconds'] = time.perf_counter() - t0
    return out


def pooled_set(label):
    """True for the files whose lines form an ensemble of one structure."""
    return label.startswith('4C6') or 'variation' in label or ('pin' in label and 'mass' in label)


def pool_file(out):
    """The pooled estimate of an ensemble file, with the across-line check, or None."""
    if not pooled_set(out['label']) or len(out['lines']) < 3:
        return None
    ls = out['lines']
    kinds = collections.Counter(x['res'].lines[0].kind for x in ls)
    kind = kinds.most_common(1)[0][0]
    rng = (max(x['range'][0] for x in ls), min(x['range'][1] for x in ls))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        res = ov.estimate_overlap([(x['tf'], x['ch']) for x in ls], measurement_type='auto',
                                  frf_kind=kind if len(kinds) > 1 else 'auto',
                                  bands='third-octave', f_range=rng, pooled=True,
                                  time_data=[x['td'] for x in ls])
    return {'res': res, 'kind': kind, 'forced': len(kinds) > 1, 'kinds': dict(kinds),
            'ensemble': ensemble_check(res, ls)}


def ensemble_check(res, ls):
    """Per band: the across-line relative variance at fixed f, band-averaged, and the
    median over the lines of the along-frequency ``r``.

    Point: ``mean_f Var_lines(Re Y) / (mean_f mean_lines Re Y)^2``; transfer: the same
    with ``|Y|^2``. Variances over lines use ``ddof=1``. Bins not finite in every
    line are dropped.
    """
    P = res.pooled
    f = np.asarray(ls[0]['tf'].freq_axis, dtype=float)
    Ys = []
    for x, L in zip(ls, res.lines):
        H = np.asarray(x['tf'].tf_data).reshape(len(f), -1)[:, x['ch']].astype(complex)
        cal = x['tf'].channel_cal_factors
        H = H * (1.0 if cal is None else float(np.ravel(cal)[x['ch']]))
        Y = to_mobility(f, H, L.measurement_type)
        Ys.append(-Y if L.polarity_flipped else Y)
    Ys = np.array(Ys)
    across = np.full(res.fc.size, np.nan)
    along = np.full(res.fc.size, np.nan)
    for k in range(res.fc.size):
        i0, i1 = np.searchsorted(f, res.f_lo[k]), np.searchsorted(f, res.f_hi[k])
        Yb = Ys[:, i0:i1]
        good = np.all(np.isfinite(Yb), axis=0)
        if good.sum() < ov.MIN_BAND_BINS:
            continue
        Yb = Yb[:, good]
        q = Yb.real if P.kind == 'point' else np.abs(Yb) ** 2
        across[k] = np.mean(np.var(q, axis=0, ddof=1)) / np.mean(q) ** 2
        rs = np.array([L.r[k] for L in res.lines])
        if np.isfinite(rs).any():
            along[k] = float(np.nanmedian(rs))
    return {'across': across, 'along': along}


# --- timings ---------------------------------------------------------------------------

def best_of(fn, n=3):
    """The shortest of ``n`` wall-clock times of ``fn()``, in seconds."""
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t0)
    return min(times)


def timings(files):
    """Native timings against the spec's budgets, on the beam set and one 4C6 line."""
    out = []
    beam = next((f for f in files if f[1] == 'beam'), None)
    plate = next((f for f in files if f[1] == '4C6 plate'), None)
    quiet = warnings.catch_warnings()
    with quiet:
        warnings.simplefilter('ignore')
        if beam is not None:
            tf = load(beam[0]).tf_data_list[0]
            lines = [(tf, c) for c in range(tf.tf_data.shape[1])]
            f = np.asarray(tf.freq_axis)
            for what, kw in (('default range, no decay', {}),
                             ('third octaves to 20 kHz, no decay', {'f_range': (25.0, 20000.0)}),
                             ('third octaves to 20 kHz, band decay', {'f_range': (25.0, 20000.0),
                                                                      'band_decay': True})):
                t = best_of(lambda: ov.estimate_overlap(lines, measurement_type='auto', **kw))
                out.append(('beam set, 3 lines', f'{f.size} bins', what, t, 1.0))
            res = ov.estimate_overlap(lines, measurement_type='auto', f_range=(25.0, 20000.0))
            k = int(np.argmin(np.abs(res.fc - 1000)))
            t = best_of(lambda: ov.evidence(res, k, 1), n=5)
            out.append(('beam set, one band', '1 kHz band', 'evidence()', t, 0.2))
        if plate is not None:
            dset = load(plate[0])
            tf = dset.tf_data_list[0]
            t = best_of(lambda: ov.estimate_overlap(tf, 0, measurement_type='auto'), n=5)
            out.append(('4C6 plate, 1 line', f'{len(tf.freq_axis)} bins', 'default range', t, 1.0))
    return out


# --- figures ----------------------------------------------------------------------------

def save_png(fig, path, dpi=100):
    """Save a figure as a 256-colour PNG (keeps each figure near or under 150 KB)."""
    import matplotlib.pyplot as plt
    buf = io.BytesIO()
    fig.savefig(buf, dpi=dpi, format='png')
    plt.close(fig)
    try:
        from PIL import Image
    except ImportError:                             # pragma: no cover - matplotlib ships Pillow
        Path(path).write_bytes(buf.getvalue())
        return
    buf.seek(0)
    img = Image.open(buf).convert('RGB').quantize(colors=256, dither=Image.Dither.NONE)
    img.save(path, optimize=True)


def _envelope(f, ydb, n=1500):
    """``(f, max dB)`` over ``n`` log-spaced cells, for drawing a dense |Y| cheaply."""
    good = (f > 0) & np.isfinite(ydb)
    f, ydb = f[good], ydb[good]
    if f.size <= 2 * n:
        return f, ydb
    edges = np.geomspace(f[0], f[-1] * 1.0001, n + 1)
    idx = np.searchsorted(edges, f, side='right') - 1
    order = np.argsort(idx, kind='stable')
    cells, starts = np.unique(idx[order], return_index=True)
    mx = np.maximum.reduceat(ydb[order], starts)
    fc = np.sqrt(edges[cells] * edges[cells + 1])
    return fc, mx


def _shade(ax, res, L):
    """Shade every band by its regime."""
    for k, regime in enumerate(L.regime):
        style = REGIME_SHADE.get(regime)
        if style is None:
            continue
        colour, alpha, hatch = style
        if hatch:
            ax.axvspan(res.f_lo[k], res.f_hi[k], facecolor='none', edgecolor='#999',
                       hatch=hatch, linewidth=0, alpha=0.6)
        else:
            ax.axvspan(res.f_lo[k], res.f_hi[k], color=colour, alpha=alpha, linewidth=0)


def _whiskers(ax, x, y, lo, hi, colour, marker, filled=True, size=5, alpha=1.0):
    """Points with 16-84 % whiskers; an infinite top draws an upward caret."""
    x, y, lo, hi = (np.asarray(v, dtype=float) for v in (x, y, lo, hi))
    ok = np.isfinite(y) & (y > 0)
    if not ok.any():
        return
    face = colour if filled else 'none'
    ax.plot(x[ok], y[ok], marker, ls='none', color=colour, mfc=face, ms=size, alpha=alpha)
    for xi, yi, l, h in zip(x[ok], y[ok], lo[ok], hi[ok]):
        l = l if np.isfinite(l) and l > 0 else yi
        if np.isinf(h):
            ax.plot([xi, xi], [l, yi * 1.6], color=colour, lw=0.8, alpha=alpha)
            ax.plot(xi, yi * 1.6, '^', color=colour, ms=size - 1, alpha=alpha)
        elif np.isfinite(h):
            ax.plot([xi, xi], [l, h], color=colour, lw=0.8, alpha=alpha)


def figure(fr, path):
    """The five-panel figure of one file: |Y|, eta, m, 1/n and M on a shared log-f axis."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    lines = fr['lines']
    pooled = fr['pooled']
    many = len(lines) > 4
    colours = plt.get_cmap('tab10' if len(lines) <= 10 else 'tab20')
    fig, axes = plt.subplots(5, 1, figsize=(8.0, 10.5), sharex=True,
                             gridspec_kw={'height_ratios': [1.4, 1, 1, 1, 1]})
    if pooled:
        shade_res, shade_line = pooled['res'], pooled['res'].pooled
    else:                                         # the line with the most measured bands
        best = max(lines, key=lambda x: sum(r in VARIANCE + ('separate', 'under-resolved')
                                            for r in x['res'].lines[0].regime))
        shade_res, shade_line = best['res'], best['res'].lines[0]
    for ax in axes:
        _shade(ax, shade_res, shade_line)
    fmin, fmax = np.inf, 0.0
    for i, x in enumerate(lines):
        res, L = x['res'], x['res'].lines[0]
        c = colours(i % colours.N)
        a = 0.35 if (many or pooled) else 1.0
        sz = 3 if (many or pooled) else 5
        f = np.asarray(x['tf'].freq_axis, dtype=float)
        H = np.asarray(x['tf'].tf_data).reshape(len(f), -1)[:, x['ch']].astype(complex)
        cal = x['tf'].channel_cal_factors
        H = H * (1.0 if cal is None else float(np.ravel(cal)[x['ch']]))
        lo, hi = x['range']
        sel = (f >= lo) & (f <= hi)
        Y = to_mobility(f[sel], H[sel], L.measurement_type)
        with np.errstate(divide='ignore', invalid='ignore'):
            fe, ye = _envelope(f[sel], 20 * np.log10(np.abs(Y)))
        axes[0].plot(fe, ye, color=c, lw=0.5, alpha=0.5 if (many or pooled) else 0.8)
        with np.errstate(divide='ignore', invalid='ignore'):
            axes[0].plot(res.fc, 20 * np.log10(np.abs(L.Y_dir)), 'o-', color=c, ms=2, lw=0.8,
                         alpha=a)
        fmin, fmax = min(fmin, res.f_lo[0] if res.fc.size else lo), max(fmax, hi)
        resolved = np.array([r != 'under-resolved' for r in L.regime])
        e = np.where(resolved, L.eta, np.nan)
        _whiskers(axes[1], res.fc, e, L.eta_lo, L.eta_hi, c, 'o', size=sz, alpha=a)
        _whiskers(axes[1], res.fc, np.where(~resolved, L.eta, np.nan), L.eta_lo, L.eta_hi, c,
                  'o', size=sz, alpha=0.35 * a)
        trusted = L.eta_decay_trusted.astype(bool)
        axes[1].plot(res.fc[trusted], L.eta_decay[trusted], 'o', mfc='none', color=c, ms=sz + 1,
                     alpha=a)
        axes[1].plot(res.fc, L.eta_fit, 'x', color=c, ms=sz + 1, alpha=a)
        var = np.isin(L.regime, VARIANCE)
        _whiskers(axes[2], res.fc, np.where(var, L.m_var, np.nan), L.m_var_lo, L.m_var_hi, c, 'o',
                  size=sz, alpha=a)
        axes[2].plot(res.fc, np.where(var, L.m_reim, np.nan), 'o', mfc='none', color=c,
                     ms=sz + 1, alpha=a)
        sep = np.array([r in ('separate', 'under-resolved') for r in L.regime])
        _whiskers(axes[2], res.fc, np.where(sep, L.m, np.nan), L.m_lo, L.m_hi, c, 'x',
                  size=sz + 1, alpha=a)
        with np.errstate(divide='ignore', invalid='ignore'):
            _whiskers(axes[3], res.fc, np.where(var, 1 / L.n, np.nan), 1 / L.n_hi, 1 / L.n_lo, c,
                      'o', size=sz, alpha=a)
            axes[3].plot(res.fc, np.where(var, 1 / L.n_reim, np.nan), 'o', mfc='none', color=c,
                         ms=sz + 1, alpha=a)
            axes[3].plot(res.fc, np.where(L.peak_count > 0, 1 / L.n_peaks, np.nan), 'x', color=c,
                         ms=sz + 1, alpha=a)
            axes[3].plot(res.fc, np.where(L.fit_count > 0, 1 / L.n_fit, np.nan), '+', color=c,
                         ms=sz + 2, alpha=a)
        _whiskers(axes[4], res.fc, L.M, L.M_lo, L.M_hi, c, 'o', size=sz, alpha=a)
    if pooled:
        res, P = pooled['res'], pooled['res'].pooled
        with np.errstate(divide='ignore', invalid='ignore'):
            axes[0].plot(res.fc, 20 * np.log10(np.abs(P.Y_dir)), 's-', color=INK, ms=3, lw=1.2)
            _whiskers(axes[1], res.fc, P.eta, P.eta_lo, P.eta_hi, INK, 's', size=5)
            _whiskers(axes[2], res.fc, P.m, P.m_lo, P.m_hi, INK, 's', size=5)
            _whiskers(axes[3], res.fc, 1 / P.n, 1 / P.n_hi, 1 / P.n_lo, INK, 's', size=5)
            _whiskers(axes[4], res.fc, P.M, P.M_lo, P.M_hi, INK, 's', size=5)
    axes[2].axhline(1.0, color='#666', lw=0.6, ls='--')
    names = ['|Y| (dB re 1, mobility)', 'loss factor η', 'overlap m', 'spacing 1/n (Hz)',
             'mass M (kg)']
    for ax, name in zip(axes, names):
        ax.set_ylabel(name, fontsize=8)
        ax.tick_params(labelsize=7)
        if ax is not axes[0]:
            ax.set_yscale('log')
    reasons = {x['res'].lines[0].mass_reason for x in lines} - {''}
    if not any(np.isfinite(x['res'].lines[0].M).any() for x in lines):
        axes[4].text(0.5, 0.5, 'no mass: ' + ('; '.join(sorted(reasons)) or 'no density'),
                     transform=axes[4].transAxes, ha='center', va='center', fontsize=8,
                     color='#555')
        axes[4].set_yscale('linear')
        axes[4].set_yticks([])
    axes[-1].set_xscale('log')
    if np.isfinite(fmin) and fmax > fmin:
        axes[-1].set_xlim(fmin, fmax)
    axes[-1].set_xlabel('frequency (Hz)', fontsize=8)
    handles = [Line2D([], [], marker='o', ls='none', color=INK, label='correlation / variance'),
               Line2D([], [], marker='o', ls='none', mfc='none', color=INK,
                      label='band decay (η) / Re+Im (m, 1/n)'),
               Line2D([], [], marker='x', ls='none', color=INK, label='fitted modes (η) / peaks'),
               Line2D([], [], marker='+', ls='none', color=INK, label='fitted modes (1/n)')]
    if pooled:
        handles.append(Line2D([], [], marker='s', ls='none', color=INK, label='pooled'))
    axes[1].legend(handles=handles, fontsize=6, loc='best', framealpha=0.7)
    shade = 'pooled' if pooled else (best['name'] if len(lines) > 1 else 'its')
    axes[0].set_title(f"{fr['label']}: {len(lines)} line(s); shading: {shade} regimes\n"
                      "(dotted undecided, faint separate, hatched under-resolved, grey empty, "
                      'amber noise)',
                      fontsize=8)
    fig.tight_layout()
    save_png(fig, path)


def figure_reference_a(rows, path):
    """eta / fitted 2*zeta against the fitted half-power width in bins, by regime."""
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), sharey=True)
    styles = {'statistical': ('o', '#1f77b4'), 'undecided': ('D', '#9467bd'),
              'separate': ('s', '#2ca02c'), 'under-resolved': ('^', '#d62728')}
    for regime, (mk, c) in styles.items():
        sel = [r for r in rows if r['regime'] == regime]
        if not sel:
            continue
        x_fit = np.array([r['fit_bins'] for r in sel])
        x_raw = np.array([r['hw_bins'] for r in sel])
        y = np.array([r['ratio'] for r in sel])
        axes[0].plot(x_fit, y, mk, color=c, ms=4, alpha=0.6, label=f'{regime} ({len(sel)})')
        axes[1].plot(x_raw, y, mk, color=c, ms=4, alpha=0.6)
    for ax in axes:
        ax.set_xscale('log')
        ax.set_yscale('log')
        ax.axhspan(1 / 1.5, 1.5, color='#ccc', alpha=0.4, lw=0)
        ax.axvline(ov.UNDER_RESOLVED_BINS, color='#666', ls='--', lw=0.8)
        ax.axvline(9, color='#666', ls=':', lw=0.8)
        ax.tick_params(labelsize=7)
    axes[0].set_xlabel('fitted half-power width in bins, 2ζ·f_c/Δf', fontsize=8)
    axes[1].set_xlabel('raw correlation half-width in bins, hw_bins', fontsize=8)
    axes[0].set_ylabel('η / fitted 2ζ (band means)', fontsize=8)
    axes[0].legend(fontsize=7)
    axes[0].set_title('grey: within 1.5×; dashed: 3 bins; dotted: 9 bins', fontsize=8)
    fig.tight_layout()
    save_png(fig, path)


def figure_fractions(rows, path):
    """Histogram of the point fraction (Re Y > 0) over every line."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.2))
    bins = np.linspace(0, 1, 41)
    groups = (('point by name', '#d62728'), ('transfer by name', '#1f77b4'),
              ('not stated', '#999999'))
    data = [[r['fraction'] for r in rows if r['expected'] == g] for g, _ in groups]
    ax.hist(data, bins=bins, stacked=True, color=[c for _, c in groups],
            label=[f'{g} ({len(d)})' for (g, _), d in zip(groups, data)])
    ax.axvline(ov.POINT_FRACTION, color=INK, ls='--', lw=0.8)
    ax.axvline(1 - ov.POINT_FRACTION, color=INK, ls='--', lw=0.8)
    ax.set_xlabel('fraction of bins with Re Y > 0 (analysis range, as measured-as type resolved)',
                  fontsize=8)
    ax.set_ylabel('lines', fontsize=8)
    ax.legend(fontsize=7)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    save_png(fig, path)


def figure_ensemble(files, path):
    """Across-line relative variance over the along-frequency r, per band, per ensemble."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.4))
    for i, fr in enumerate(f for f in files if f['pooled']):
        res, P, ens = fr['pooled']['res'], fr['pooled']['res'].pooled, fr['pooled']['ensemble']
        with np.errstate(divide='ignore', invalid='ignore'):
            ratio = ens['across'] / ens['along']
        stat = np.isin(P.regime, VARIANCE)
        line, = ax.plot(res.fc, ratio, '-', lw=0.8, alpha=0.7, label=fr['label'])
        ax.plot(res.fc[stat], ratio[stat], 'o', color=line.get_color(), ms=4)
        ax.plot(res.fc[~stat], ratio[~stat], 'o', mfc='none', color=line.get_color(), ms=4)
    ax.axhline(1, color=INK, lw=0.6)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_xlabel('band centre (Hz)', fontsize=8)
    ax.set_ylabel('across-line relvar / along-f r', fontsize=8)
    ax.set_title('filled: pooled band statistical or undecided; open: other regimes', fontsize=8)
    ax.legend(fontsize=6, ncol=2)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    save_png(fig, path)


def figure_instruments(files, path):
    """Instrument admittances: m, spacing, mass and Re<Y> with the paper's hand-read values."""
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.5), sharex=True)
    k = 0
    for fr in files:
        if not any(w in fr['label'] for w in INSTRUMENTS) and 'ruler' not in fr['label']:
            continue
        for x in fr['lines']:
            res, L = x['res'], x['res'].lines[0]
            if L.kind != 'point':
                continue
            c = plt.get_cmap('tab10')(k % 10)
            k += 1
            name = fr['label'] + (f" {x['name']}" if len(fr['lines']) > 1 else '')
            ok = np.isin(L.regime, VARIANCE + ('separate',))
            for ax, y in zip(axes.ravel(), (L.m, 1 / L.n, L.M, L.Y_dir.real)):
                with np.errstate(divide='ignore', invalid='ignore'):
                    yy = np.where(ok, y, np.nan)
                ax.plot(res.fc, yy, 'o-', color=c, ms=3, lw=0.8, label=name)
    fv = np.array(sorted(WL_VIOLIN))
    axes[0, 0].plot(fv, [WL_VIOLIN[f][0] for f in fv], 'k--', lw=1.2, label='violin, W&L Fig 6')
    axes[0, 0].fill_between(fv, [WL_VIOLIN[f][3][0] for f in fv], [WL_VIOLIN[f][3][1] for f in fv],
                            color='k', alpha=0.1, label='six violins, W&L Fig 17b')
    axes[0, 1].plot(fv, [WL_VIOLIN[f][1] for f in fv], 'k--', lw=1.2, label='violin, Fig 7')
    axes[1, 0].plot(fv, [WL_VIOLIN[f][2] for f in fv], 'k--', lw=1.2, label='violin, Fig 8')
    fg = np.array(sorted(WL_GUITAR_REY))
    axes[1, 1].fill_between(fg, [min(WL_GUITAR_REY[f]) for f in fg],
                            [max(WL_GUITAR_REY[f]) for f in fg], color='k', alpha=0.15,
                            label='two guitars, Fig 16c')
    titles = ('overlap m', 'spacing 1/n (Hz)', 'mass M (kg), (m/s)/N assumed',
              'Re<Y> (m/s)/N, band mean of the direct field')
    for ax, t in zip(axes.ravel(), titles):
        ax.set_xscale('log')
        ax.set_yscale('log')
        ax.set_title(t, fontsize=8)
        ax.tick_params(labelsize=7)
    axes[1, 0].set_xlabel('frequency (Hz)', fontsize=8)
    axes[1, 1].set_xlabel('frequency (Hz)', fontsize=8)
    axes[0, 0].legend(fontsize=5.5, ncol=2)
    axes[1, 1].legend(fontsize=6)
    fig.suptitle("statistical, undecided and separate bands of the point lines; dashed: the "
                 "paper's test violin", fontsize=8)
    fig.tight_layout()
    save_png(fig, path)


def figure_beam(fr, path):
    """The beam's peak-count density against frequency, with a power-law fit."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.4))
    for i, x in enumerate(fr['lines']):
        res, L = x['res'], x['res'].lines[0]
        sel = L.peak_count > 0
        ax.plot(res.fc[sel], 1 / L.n_peaks[sel], 'x-', ms=5, lw=0.7,
                label=f"{x['name']} ({L.kind}) peaks")
        selfit = L.fit_count > 0
        ax.plot(res.fc[selfit], 1 / L.n_fit[selfit], '+', ms=7, color=ax.lines[-1].get_color())
        st = np.isin(L.regime, VARIANCE)
        with np.errstate(divide='ignore', invalid='ignore'):
            ax.plot(res.fc[st], 1 / L.n[st], 'o', mfc='none', color=ax.lines[-1].get_color(),
                    ms=6)
    law = fr.get('beam_law')
    for name, fns in fr.get('beam_modes', {}).items():
        if fns.size >= 2:
            ax.plot(np.sqrt(fns[1:] * fns[:-1]), np.diff(fns), '.', ms=6, color='#555',
                    alpha=0.7)
    if law is not None:
        ff = np.geomspace(fr['lines'][0]['range'][0], law['top'], 50)
        ax.plot(ff, law['a'] * ff ** law['c'], 'k--', lw=0.8,
                label=f"listed modes (dots): spacing ∝ f^{law['c']:.2f}")
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_xlabel('band centre (Hz)', fontsize=8)
    ax.set_ylabel('spacing 1/n (Hz)', fontsize=8)
    ax.set_title('x: peak count; +: fitted modes; o: variance route (statistical or undecided)',
                 fontsize=8)
    ax.legend(fontsize=6)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    save_png(fig, path)


# --- report -----------------------------------------------------------------------------

def fmt(x, digits=3):
    """A number for a table: NaN as an en dash, inf as ∞."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return '–'
    if isinstance(x, (float, np.floating)):
        if math.isinf(x):
            return '∞'
        if x == 0:
            return '0'
        return f'{x:.{digits}g}'
    return str(x)


def interval(v, lo, hi, digits=2):
    """``v [lo, hi]``, or ``≥ lo`` for an interval open above only."""
    if not np.isfinite(v):
        return '–'
    if np.isinf(hi) and np.isfinite(lo) and lo > 0:
        return f'≥ {fmt(lo, digits)}'
    return f'{fmt(v, digits)} [{fmt(lo, digits)}, {fmt(hi, digits)}]'


def regime_counts(L):
    """Counts of the regimes of a LineResult as 'st 3, sep 2, …'."""
    short = {'statistical': 'st', 'undecided': 'und', 'separate': 'sep', 'under-resolved': 'ur',
             'empty': 'emp', 'noise': 'noise'}
    c = collections.Counter(L.regime)
    return ', '.join(f'{short[r]} {c[r]}' for r in ov.REGIMES if c[r]) or 'no bands'


def merge_counts(Ls):
    """Regime counts summed over several LineResults."""
    short = {'statistical': 'st', 'undecided': 'und', 'separate': 'sep', 'under-resolved': 'ur',
             'empty': 'emp', 'noise': 'noise'}
    c = collections.Counter(r for L in Ls for r in L.regime)
    return ', '.join(f'{short[r]} {c[r]}' for r in ov.REGIMES if c[r]) or 'no bands'


def expected_kind(label, name, n_lines):
    """The kind a line's file name or column states, or 'not stated'."""
    if any(w in label for w in INSTRUMENTS):
        return 'point by name'
    if 'H11' in label or 'H22' in label:
        return 'point by name'
    if 'H12' in label:
        return 'transfer by name'
    return 'not stated'


def section_datasets(files):
    """The datasets table: lines, kind, type, Δf, ranges and regimes."""
    out = ['## Datasets', '',
           'One row per file. Kind: the lines classed point / transfer, with the range of the '
           'point fraction (fraction of bins with Re Y > 0, after the type is resolved). Type: '
           "the measured-as types 'auto' resolved to. Regimes are summed over the lines' bands "
           '(st statistical, und undecided, sep separate, ur under-resolved, emp empty). '
           '"Default" is '
           "`estimate_overlap`'s own `f_range`; \"analysis\" is the range this report uses "
           '(below).', '',
           '| label | lines | Δf (Hz) | kind (fraction) | type | time record | analysis range (Hz) '
           '| regimes, analysis range | default range (Hz) | regimes, default range | fit |',
           '|---|---|---|---|---|---|---|---|---|---|---|']
    for fr in files:
        Ls = [x['res'].lines[0] for x in fr['lines']]
        Dflt = [x['default'].lines[0] for x in fr['lines']]
        kinds = collections.Counter(L.kind for L in Ls)
        fr_ = np.array([L.kind_fraction for L in Ls])
        kind = ', '.join(f'{k} {n}' for k, n in kinds.items()) + \
            f' ({fmt(fr_.min(), 2)}–{fmt(fr_.max(), 2)})'
        types = ', '.join(f'{k} {n}' for k, n in collections.Counter(
            L.measurement_type for L in Ls).items())
        tds = collections.Counter(x['td_note'] or 'none' for x in fr['lines'])
        rng = sorted({(round(x['range'][0]), round(x['range'][1])) for x in fr['lines']})
        drng = sorted({(round(x['default'].settings['f_range'][0]),
                        round(x['default'].settings['f_range'][1])) for x in fr['lines']})
        fits = collections.Counter(x['fit_source'] or 'none' for x in fr['lines'])
        dk = collections.Counter(L.kind for L in Dflt)
        out.append(
            f"| {fr['label']} | {len(Ls)} | {fmt(fr['lines'][0]['df'], 3)} | {kind} | {types} | "
            f"{', '.join(f'{k} {n}' for k, n in tds.items())} | "
            f"{'; '.join(f'{a}–{b}' for a, b in rng)} | {merge_counts(Ls)} | "
            f"{'; '.join(f'{a}–{b}' for a, b in drng)} | {merge_counts(Dflt)} "
            f"(kinds: {', '.join(f'{k} {n}' for k, n in dk.items())}) | "
            f"{', '.join(f'{k} {n}' for k, n in fits.items())} |")
    notes = [(fr['label'], x['name'], x['range_note']) for fr in files for x in fr['lines']
             if x['range_note']]
    if notes:
        out += ['', 'Range notes: ' + '; '.join(f'{a} {b}: {c}' for a, b, c in notes) + '.']
    return out


def section_rules(files):
    """What the table-top noise rule, 'undecided', the mass spread and the kind flag did."""
    top = ov.load_tables()['m_grid'][-1]
    out = ["## Table-top noise, 'undecided', hidden masses and an undecided kind", '',
           'Counted over the analysis-range run of every line, then over the pooled bands. '
           "Table-top noise: a band that would be 'statistical' but whose variance reads a "
           f'lower bound at the top of the tables ({top:g}) on a line with no time record and '
           f"no usable coherence, now 'noise' (reason \"{TOP_NOISE}: ...\"). Other noise: "
           "the time-record or coherence gate. 'undecided': a 'statistical' band whose "
           f'16–84 % m interval reaches below {ov.SEPARATE_M:g}. Mass hidden: a band whose '
           f'mass interval is wider than ×{ov.MASS_MAX_SPREAD:g} or open at an end.', '',
           '| group | line-bands | table-top noise | other noise | statistical | undecided '
           '| mass shown | mass hidden |', '|---|---|---|---|---|---|---|---|']
    tally = collections.defaultdict(collections.Counter)
    for fr in files:
        for x in fr['lines']:
            L = x['res'].lines[0]
            for g in (_group(fr['label']), 'all'):
                c = tally[g]
                for k, regime in enumerate(L.regime):
                    c['bands'] += 1
                    top = regime == 'noise' and TOP_NOISE in L.reason[k]
                    c['top'] += top
                    c['other noise'] += regime == 'noise' and not top
                    c[regime] += 1
                    c['shown'] += bool(np.isfinite(L.M[k]))
                    c['hidden'] += 'mass not shown' in L.reason[k]
                    c['caution'] += (regime in VARIANCE
                                     and 'near the resolution limit' in L.reason[k])
    for g in ('4C6', '3C6', 'beam', 'brake', 'instruments', 'ruler', 'all'):
        c = tally.get(g)
        if c:
            out.append(f"| {g} | {c['bands']} | {c['top']} | {c['other noise']} | "
                       f"{c['statistical']} | {c['undecided']} | {c['shown']} | {c['hidden']} |")
    c_all, c_ins = tally['all'], tally['instruments']
    out += ['', "The caution near the resolution limit (raw half-width under `HW_GEN` bins) is "
            f"on {c_all['caution']} of the {c_all['statistical'] + c_all['undecided']} "
            "line-bands with a variance m ('statistical' or 'undecided'); in the instrument "
            f"files on {c_ins['caution']} of {c_ins['statistical'] + c_ins['undecided']}."]
    pooled = [fr for fr in files if fr['pooled']]
    if pooled:
        out += ['', 'Pooled bands:', '',
                '| ensemble | bands | table-top noise | statistical | undecided | mass shown '
                '| mass hidden | lines kind undecided |', '|---|---|---|---|---|---|---|---|']
        for fr in pooled:
            res, P = fr['pooled']['res'], fr['pooled']['res'].pooled
            top = [fc for fc, r, why in zip(res.fc, P.regime, P.reason)
                   if r == 'noise' and TOP_NOISE in why]
            out.append(f"| {fr['label']} | {res.fc.size} | {len(top)}"
                       + (f" ({', '.join(f'{fc:.0f}' for fc in top)} Hz)" if top else '')
                       + f" | {sum(r == 'statistical' for r in P.regime)} | "
                       f"{sum(r == 'undecided' for r in P.regime)} | "
                       f'{int(np.isfinite(P.M).sum())} | '
                       f"{sum('mass not shown' in why for why in P.reason)} | "
                       f"{sum(bool(L.kind_undecided) for L in res.lines)}/{len(res.lines)} |")
    flagged = [(fr['label'], x['name'], x['res'].lines[0]) for fr in files for x in fr['lines']
               if x['res'].lines[0].kind_undecided]
    out += ['', f'Lines with `kind_undecided` (read as transfer with a point fraction of at '
            f'least {ov.KIND_UNDECIDED_FRACTION:g} or at most {1 - ov.KIND_UNDECIDED_FRACTION:.1f}'
            f'): {len(flagged)} of {sum(len(fr["lines"]) for fr in files)}'
            + (': ' + '; '.join(f'{a} {b} {L.kind_fraction:.2f}' for a, b, L in flagged)
               if flagged else '') + '.', '']
    return out


def reference_a_rows(files):
    """One row per (line, band) holding fitted modes: η against fitted 2ζ."""
    rows = []
    for fr in files:
        for x in fr['lines']:
            res, L = x['res'], x['res'].lines[0]
            for k in range(res.fc.size):
                if not (L.fit_count[k] > 0 and np.isfinite(L.eta_fit[k]) and np.isfinite(L.eta[k])):
                    continue
                if L.regime[k] not in VARIANCE + ('separate', 'under-resolved'):
                    continue
                rows.append({'label': fr['label'], 'name': x['name'], 'fc': res.fc[k],
                             'regime': L.regime[k], 'eta': L.eta[k], 'eta_fit': L.eta_fit[k],
                             'ratio': L.eta[k] / L.eta_fit[k], 'hw_bins': L.hw_bins[k],
                             'fit_bins': L.eta_fit[k] * res.fc[k] / x['df'],
                             'fits': int(L.fit_count[k]), 'source': x['fit_source'],
                             'decay': L.eta_decay[k] if L.eta_decay_trusted[k] else np.nan})
    return rows


def _share(ratios, factor):
    """``k/N (p %)`` of ratios within ``factor`` of 1."""
    r = np.asarray(ratios, dtype=float)
    if not r.size:
        return '–'
    k = int(np.sum((r <= factor) & (r >= 1 / factor)))
    return f'{k}/{r.size} ({100 * k / r.size:.0f} %)'


def _pct(ratios):
    """Median and 16–84 % of ratios."""
    r = np.asarray(ratios, dtype=float)
    if not r.size:
        return '–'
    q16, q50, q84 = np.percentile(r, [16, 50, 84])
    return f'{q50:.2f} ({q16:.2f}–{q84:.2f})'


def _group(label):
    """The report group of a file label."""
    for key in ('4C6', '3C6', 'beam', 'brake', 'ruler'):
        if key in label:
            return key
    return 'instruments'


def section_reference_a(files, rows, fig):
    """Reference A: correlation η against the fitted 2ζ, per band."""
    out = ['## Reference A: η against fitted 2ζ', '',
           'Bands holding fitted modes, every line. The fitted 2ζ is the mean over the band\'s '
           'fitted modes (`eta_fit`). Fits come from the two files that carry a ModalData '
           '("file") or from fitting every counted peak of the \'separate\' and '
           "'under-resolved' bands (\"peaks\", see the method above). Ratio = η/2ζ: median "
           '(16–84 %).', '',
           '**Only the "file" fits are independent of the estimator.** The "peaks" fits are '
           "partly circular: the peaks fitted are the estimator's own counted peaks; each "
           f'window is fp ± {FIT_HALF_WIDTHS:g}·w, w being its correlation half-width; the '
           'width check rejects a fit whose half-power half-width exceeds half that window; '
           "and only the bands it calls 'separate' or 'under-resolved' get fits, so a band it "
           "wrongly reads as 'statistical' or 'undecided' cannot appear here as a miss. The two "
           'sources are given apart first; the tables after them pool both.', '']
    fit_tot = collections.Counter()
    for fr in files:
        for x in fr['lines']:
            if x['fits']:
                fit_tot.update(x['fits'])
    out += [f"Peak fits: {fit_tot['kept']} kept; rejected {fit_tot['phase']} for |phase| ≥ "
            f"{MAX_FIT_PHASE:g}°, {fit_tot['damping']} for ζ outside (0, 0.5), "
            f"{fit_tot['edge']} with fn at the window edge, {fit_tot['width']} with the "
            f"half-power half-width ζ·fn over half the window, {fit_tot['residual']} with a "
            f"relative residual over {MAX_FIT_RESIDUAL:g}, {fit_tot['failed']} failed.", '']
    out += ['Fit type: the type the fits support, by the median |phase| of the strongest '
            f'{FIT_TYPE_PEAKS} candidate peaks fitted as \'acc\' and as \'vel\', against the '
            "type `measurement_type='auto'` resolved to:", '',
            '| label | lines | auto type | fit type | median |phase| as acc / as vel (°) |',
            '|---|---|---|---|---|']
    for fr in files:
        info = [(x['res'].lines[0].measurement_type, x['fit_info']) for x in fr['lines']
                if x['fit_info']]
        if not info:
            continue
        autos = collections.Counter(a for a, _ in info)
        fits = collections.Counter(i[0] for _, i in info)
        pa = np.median([i[1] for _, i in info])
        pv = np.median([i[2] for _, i in info])
        out.append(f"| {fr['label']} | {len(info)} | "
                   f"{', '.join(f'{k} {n}' for k, n in autos.items())} | "
                   f"{', '.join(f'{k} {n}' for k, n in fits.items())} | {pa:.0f} / {pv:.0f} |")
    out.append('')
    out += ['By fit source ("file": the files\' own fits, independent; "peaks": seeded by the '
            'estimator, partly circular):', '',
            '| fit source | groups | regime | bands | ratio η/2ζ | within 1.5× | within 2× |',
            '|---|---|---|---|---|---|---|']
    for src in ('file', 'peaks'):
        for regime in ('separate', 'under-resolved'):
            sel = [r for r in rows if r['source'] == src and r['regime'] == regime]
            if not sel:
                continue
            groups = collections.Counter(_group(r['label']) for r in sel)
            rat = [r['ratio'] for r in sel]
            out.append(f"| {src} | {', '.join(f'{k} {n}' for k, n in groups.items())} | "
                       f'{regime} | {len(sel)} | {_pct(rat)} | {_share(rat, 1.5)} | '
                       f'{_share(rat, 2)} |')
    out += ['', 'Both sources pooled, by group:', '',
            '| group | regime | bands | ratio η/2ζ | within 1.5× | within 2× |',
            '|---|---|---|---|---|---|']

    def group(r):
        return _group(r['label'])
    for g in ('4C6', '3C6', 'beam', 'brake', 'instruments', 'ruler', 'all'):
        both = 'statistical, undecided + separate'
        for regime in ('statistical', 'undecided', 'separate', both, 'under-resolved'):
            sel = [r for r in rows if (g == 'all' or group(r) == g)
                   and (r['regime'] == regime or (regime == both and r['regime'] in
                                                  VARIANCE + ('separate',)))]
            if not sel or (regime == both and not any(r['regime'] in VARIANCE for r in sel)):
                continue
            rat = [r['ratio'] for r in sel]
            out.append(f'| {g} | {regime} | {len(sel)} | {_pct(rat)} | {_share(rat, 1.5)} | '
                       f'{_share(rat, 2)} |')
    out += ['', 'By the fitted half-power width in bins (2ζ·f_c/Δf), all groups, one row per '
            'regime in which η was reported (the ratio is over that row\'s bands only):', '',
            '| fitted width (bins) | regime | bands | fit source | ratio η/2ζ | within 1.5× |',
            '|---|---|---|---|---|---|']
    edges = [0, 1.5, 3, 6, 9, 20, 1e9]
    for a, b in zip(edges[:-1], edges[1:]):
        inbin = [r for r in rows if a <= r['fit_bins'] < b]
        for regime in ('under-resolved', 'separate', 'undecided', 'statistical'):
            sel = [r for r in inbin if r['regime'] == regime]
            if not sel:
                continue
            src = collections.Counter(r['source'] for r in sel)
            out.append(f"| {a:g}–{'∞' if b > 1e8 else f'{b:g}'} | {regime} | {len(sel)} | "
                       f"{', '.join(f'{k} {n}' for k, n in src.items())} | "
                       f"{_pct([r['ratio'] for r in sel])} | "
                       f"{_share([r['ratio'] for r in sel], 1.5)} |")
    out += ['', "'Statistical' and 'undecided' bands get no peak fits (the brief fits "
            "'separate' and 'under-resolved' bands only), so their η is checked against the "
            'band decay '
            '(route 5, trusted bands only), which is independent of the correlation width:', '',
            '| group | regime | bands | ratio η/η_decay | within 1.5× | within 2× |',
            '|---|---|---|---|---|---|']
    for g in ('4C6', '3C6', 'beam', 'brake', 'instruments', 'ruler', 'all'):
        for regime in ('statistical', 'undecided', 'statistical or undecided', 'separate'):
            take = VARIANCE if regime == 'statistical or undecided' else (regime,)
            rat = []
            for fr in files:
                if g != 'all' and _group(fr['label']) != g:
                    continue
                for x in fr['lines']:
                    L = x['res'].lines[0]
                    for k in range(L.eta.size):
                        if (L.regime[k] in take and L.eta_decay_trusted[k]
                                and np.isfinite(L.eta[k]) and L.eta_decay[k] > 0):
                            rat.append(L.eta[k] / L.eta_decay[k])
            if rat:
                out.append(f'| {g} | {regime} | {len(rat)} | {_pct(rat)} | {_share(rat, 1.5)} | '
                           f'{_share(rat, 2)} |')
    dec = [r for r in rows if np.isfinite(r['decay'])]
    if dec:
        out += ['', f"Band decay (route 5, trusted bands) against the same fits: η_decay/2ζ "
                f"{_pct([r['decay'] / r['eta_fit'] for r in dec])} over {len(dec)} bands, "
                f"{_share([r['decay'] / r['eta_fit'] for r in dec], 1.5)} within 1.5×."]
    out += ['', f'![Reference A]({fig})', '']
    return out


def section_reference_b(files, fig):
    """Reference B: each line against pooled, and the ensemble check."""
    out = ['## Reference B: each line against pooled, and the ensemble check', '',
           'For each ensemble file: per band, the pooled regime and m (16–84 % interval; ≥ a '
           "lower bound), the lines' own m (median and 16–84 % over the lines with an m), how "
           "many lines carry a variance m ('statistical' or 'undecided'), and the ensemble "
           'ratio: the across-line relative '
           'variance at fixed frequency, band-averaged (Re Y for a point FRF, |Y|² for a '
           "transfer FRF, variance over lines with ddof = 1), over the median of the lines' "
           'along-frequency r. Ergodicity, which the method rests on, predicts a ratio near 1. '
           '"k ≥" after the lines\' m: k of those lines give m only as a lower bound (one line '
           'reads a lower bound when its r lies at or below the 84th-percentile curve\'s floor, '
           'and its m is then the 16th-percentile crossing); a pooled m of at least 3 lines is '
           "judged against the median curve's floor instead, so a pooled m above the lines' "
           'bounds does not contradict them.', '']
    stat_bands = []
    for fr in files:
        if not fr['pooled']:
            continue
        p = fr['pooled']
        res, P, ens = p['res'], p['res'].pooled, p['ensemble']
        n = len(res.lines)
        note = (f" Kinds were mixed ({', '.join(f'{k} {v}' for k, v in p['kinds'].items())}), "
                f"so the pooled run forced frf_kind='{p['kind']}'.") if p['forced'] else ''
        out += [f"### {fr['label']} ({n} lines, {P.kind})", '',
                f"Pooled regimes: {regime_counts(P)}.{note}", '',
                '| band (Hz) | pooled regime | pooled m | lines m, median (16–84 %) | '
                'lines st or und | '
                'pooled η | lines η, median | ratio across/along |', '|---|---|---|---|---|---|---|---|']
        for k in range(res.fc.size):
            if P.regime[k] in ('empty',) and not np.isfinite(ens['across'][k]):
                continue
            lm = np.array([L.m[k] for L in res.lines])
            lb = sum(bool(L.m_lower_bound[k]) for L in res.lines if np.isfinite(L.m[k]))
            lm = lm[np.isfinite(lm)]
            lms = (f'{np.median(lm):.2g} ({np.percentile(lm, 16):.2g}–{np.percentile(lm, 84):.2g})'
                   + (f', {lb} ≥' if lb else '') if lm.size else '–')
            st = sum(L.regime[k] in VARIANCE for L in res.lines)
            with np.errstate(divide='ignore', invalid='ignore'):
                ratio = ens['across'][k] / ens['along'][k]
            if P.regime[k] in VARIANCE:
                stat_bands.append((fr['label'], res.fc[k], P.regime[k], ratio, P.m[k],
                                   bool(P.m_lower_bound[k])))
            le = np.array([L.eta[k] for L in res.lines])
            le = le[np.isfinite(le)]
            out.append(f'| {res.fc[k]:.0f} | {P.regime[k]} | {interval(P.m[k], P.m_lo[k], P.m_hi[k])} '
                       f'| {lms} | {st}/{n} | {fmt(P.eta[k], 2)} | '
                       f"{fmt(float(np.median(le)), 2) if le.size else '–'} | {fmt(ratio, 2)} |")
        out.append('')
    if stat_bands:
        out += ["Every pooled 'statistical' or 'undecided' band, with its ensemble ratio and "
                'pooled m:', '',
                '| ensemble | band (Hz) | pooled regime | pooled m | ratio across/along |',
                '|---|---|---|---|---|']
        for label, fc, regime, ratio, m, lb in stat_bands:
            out.append(f"| {label} | {fc:.0f} | {regime} | {'≥ ' if lb else ''}{fmt(m, 2)} | "
                       f'{fmt(ratio, 2)} |')
        out.append('')
    out += [f'![ensemble ratio]({fig})', '']
    return out


def beam_modes(fr, prominence_db=10.0, top=2500.0):
    """An independent mode list per beam line, for the beam section.

    Peaks of ``20*log10|H|`` with at least ``prominence_db`` of prominence, at
    least 10 Hz apart, below ``top`` Hz, each fitted with
    ``modal_fit_single_channel`` (the type the line's fits support, else 'acc')
    over 0.4 of the distance to its nearest neighbour; fits are kept by the
    Reference A rules. Returns ``{line name: sorted fn}`` and the power law
    ``spacing = a*f**c`` fitted to the consecutive spacings of every line,
    against their mid frequencies.
    """
    from scipy.signal import find_peaks
    modes, xs, ys = {}, [], []
    for x in fr['lines']:
        tf, ch = x['tf'], x['ch']
        f = np.asarray(tf.freq_axis, dtype=float)
        df = float(f[1] - f[0])
        H = np.asarray(tf.tf_data).reshape(len(f), -1)[:, ch]
        lo, hi = x['range'][0], min(x['range'][1], top)
        sel = np.flatnonzero((f >= lo) & (f <= hi))
        with np.errstate(divide='ignore'):
            db = 20 * np.log10(np.abs(H[sel]))
        pk, _ = find_peaks(db, prominence=prominence_db, distance=max(1, int(10 / df)))
        fp = f[sel][pk]
        mt = x['fit_info'][0] if x['fit_info'] else 'acc'
        fns = []
        for i, f0 in enumerate(fp):
            gaps = np.abs(np.delete(fp, i) - f0)
            half = max(0.4 * (gaps.min() if gaps.size else f0), 5 * df)
            try:
                xx, resid = _fit_one(tf, ch, f0, half, mt)
            except Exception:                      # noqa: BLE001 - a failed fit is dropped
                continue
            fn, zn, _, pn = xx[:4]
            if (abs(math.degrees(pn)) < MAX_FIT_PHASE and 0 < zn < 0.5 and f0 - half + df < fn
                    < f0 + half - df and zn * fn <= half / 2 and resid <= MAX_FIT_RESIDUAL):
                fns.append(fn)
        fns = np.sort(fns)
        modes[x['name']] = fns
        if fns.size >= 3:
            xs += list(np.sqrt(fns[1:] * fns[:-1]))
            ys += list(np.diff(fns))
    law = None
    if len(xs) >= 4:
        c, lna = np.polyfit(np.log(xs), np.log(ys), 1)
        resid = np.log(ys) - (lna + c * np.log(xs))
        law = {'a': math.exp(lna), 'c': c, 'scatter': float(np.std(resid)), 'n': len(xs),
               'top': top, 'prominence': prominence_db}
    return modes, law


def section_beam(fr, fig):
    """Beam: regimes per column, peak count against an independent fitted mode list."""
    out = ['## Beam', '']
    for x in fr['lines']:
        L = x['res'].lines[0]
        out.append(f"- {x['name']}: {L.kind} ({fmt(L.kind_fraction, 3)}), measured as "
                   f"{L.measurement_type}, range {x['range'][0]:.0f}–{x['range'][1]:.0f} Hz"
                   f"{' (' + x['range_note'] + ')' if x['range_note'] else ''}: "
                   f"{regime_counts(L)}.")
    modes, law = fr['beam_modes'], fr['beam_law']
    out += ['', 'The independent mode list: every peak of 20·log10|H| with ≥ '
            f"{law['prominence'] if law else 10:g} dB prominence below "
            f"{law['top'] if law else 2500:g} Hz, fitted one at a time (`beam_modes` in the script). "
            'Per band, each column: regime: counted peaks (estimator) / modes in the list / '
            'mean spacing of the listed modes (Hz) / 1/n of the estimator\'s headline route (Hz).',
            '', '| band (Hz) | ' + ' | '.join(x['name'] for x in fr['lines']) + ' |',
            '|---|' + '---|' * len(fr['lines'])]
    res0 = fr['lines'][0]['res']
    sep = []                                   # (line, fc, estimator 1/n, listed spacing)
    for k in range(res0.fc.size):
        cells = []
        for x in fr['lines']:
            L, res = x['res'].lines[0], x['res']
            fns = modes.get(x['name'], np.array([]))
            inside = fns[(fns >= res.f_lo[k]) & (fns < res.f_hi[k])]
            sp, spv = '–', float('nan')
            if fns.size >= 2:
                mids = np.sqrt(fns[1:] * fns[:-1])
                gaps = np.diff(fns)[(mids >= res.f_lo[k]) & (mids < res.f_hi[k])]
                if gaps.size:
                    spv = float(np.mean(gaps))
                    sp = f'{spv:.3g}'
            with np.errstate(divide='ignore', invalid='ignore'):
                cells.append(f"{L.regime[k][:3]}: {fmt(L.peak_count[k], 3)} / {inside.size} / "
                             f"{sp} / {fmt(1 / L.n[k], 3)}")
                if L.regime[k] == 'separate' and np.isfinite(L.n[k]) and L.n[k] > 0:
                    sep.append((x['name'], float(res.fc[k]), float(1 / L.n[k]), spv,
                                float(L.peak_count[k]), float(res.f_hi[k] - res.f_lo[k])))
        out.append(f'| {res0.fc[k]:.0f} | ' + ' | '.join(cells) + ' |')
    if law:
        out += ['', f"A power law fitted to the {law['n']} consecutive spacings of the listed "
                f"modes (all lines): spacing ∝ f^{law['c']:.2f} (rms scatter {law['scatter']:.2f} "
                'in ln spacing). A uniform Euler–Bernoulli beam in bending has spacing ∝ f^0.5 '
                '(n ∝ f^-0.5). This is the reference\'s trend, not the estimator\'s.']
    if sep:
        out += ['', "The estimator's own 1/n in its 'separate' bands, against the listed "
                'spacing in the same band:', '',
                '| line | band (Hz) | counted peaks | band width B (Hz) | B / peaks (Hz) | '
                'estimator 1/n (Hz) | listed spacing (Hz) | ratio 1/n / listed |',
                '|---|---|---|---|---|---|---|---|']
        for name, fc, inv_n, spv, cnt, B in sep:
            out.append(f'| {name} | {fc:.0f} | {fmt(cnt)} | {B:.0f} | {fmt(B / cnt, 3)} | '
                       f'{inv_n:.3g} | {fmt(spv, 3)} | '
                       f'{fmt(inv_n / spv if np.isfinite(spv) else float("nan"), 2)} |')
        fcs = np.array([s[1] for s in sep])
        invs = np.array([s[2] for s in sep])
        if np.unique(fcs).size >= 3:
            c = np.polyfit(np.log(fcs), np.log(invs), 1)[0]
            out += ['', f"A power law fitted to the estimator's {len(sep)} 'separate' line-bands: "
                    f'1/n ∝ f^{c:.2f} over {fcs.min():.0f}–{fcs.max():.0f} Hz, against '
                    f"f^{law['c']:.2f} for the listed modes." if law else '']
    out += ['', f'![beam spacing]({fig})', '']
    return out


def section_brake(files):
    """Brake: the disc's overlap and the pins above 2 kHz."""
    out = ['## Brake', '']
    for fr in files:
        if 'brake' not in fr['label']:
            continue
        out.append(f"### {fr['label']}")
        out.append('')
        for x in fr['lines']:
            res, L = x['res'], x['res'].lines[0]
            m = L.m[np.isfinite(L.m)]
            out.append(f"- {x['name']}: {L.kind} ({fmt(L.kind_fraction, 3)}), "
                       f"{L.measurement_type}; {regime_counts(L)}; m median "
                       f"{fmt(float(np.median(m)) if m.size else float('nan'), 2)} "
                       f"(max {fmt(float(m.max()) if m.size else float('nan'), 2)}) over {m.size} "
                       'bands.')
        res = fr['lines'][0]['res']
        above = res.fc > 2000
        if 'pin' in fr['label'] and above.any():
            reasons = collections.Counter()
            regimes = collections.Counter()
            for x in fr['lines']:
                L = x['res'].lines[0]
                for k in np.flatnonzero(above):
                    regimes[L.regime[k]] += 1
                    why = L.reason[k]
                    if L.regime[k] in VARIANCE:
                        why = ('m at the table top (≥ 30)' if L.m[k] >= 29.9 or (
                            L.m_lower_bound[k] and np.isinf(L.m_hi[k]) and L.m[k] >= 29.9)
                            else f'm {L.m[k]:.2g}')
                    reasons[f'{L.regime[k]}: {why}'] += 1
            out += ['', f"Bands above 2 kHz, all lines: {', '.join(f'{k} {v}' for k, v in regimes.items())}. "
                    'Reasons:', '']
            for r, v in reasons.most_common():
                out.append(f'- {v} × {r}')
        out.append('')
    return out


def _interp_log(table, fc):
    """Log-log interpolation of a ``{f: value}`` table at ``fc`` (None outside it)."""
    fs = np.array(sorted(table), dtype=float)
    if not fs[0] <= fc <= fs[-1]:
        return None
    vals = np.array([table[f] for f in sorted(table)], dtype=float)
    return float(np.exp(np.interp(np.log(fc), np.log(fs), np.log(vals))))


def _verdict(ours, ref, factor=2.0):
    """'yes'/'no' for ``ours`` within ``factor`` of ``ref``."""
    if not (np.isfinite(ours) and ours > 0 and ref):
        return '–'
    return 'yes' if 1 / factor <= ours / ref <= factor else 'no'


def section_wl(files):
    """The comparison with Woodhouse & Langley (2012), values read by hand from its figures."""
    out = ['### Against Woodhouse & Langley (2012)', '',
           'Values read from the paper\'s figures at third-octave centres (`WL_*` in the '
           'script): Fig 6 (500–3150 Hz) and Fig 17b off the figures\' pixels, on axes calibrated '
           'from the tick marks; Fig 6 at 4000 Hz, Figs 5, 7, 8, 13c and 16c by eye, with a '
           'reading error of perhaps 10–20 %. The paper has no '
           'cellos, keyboard instruments, banjo heads or rulers: those lines are plausibility '
           'checks only (figure above). The unnamed calibrated admittance has a bridge hill '
           '(Re⟨Y⟩ rising to ~0.07 (m/s)/N at 1.6–2.5 kHz and falling above), the violin '
           'signature, so it is compared with the paper\'s violins; that identification is an '
           'assumption. Criterion: within a factor of 2. Our bands are third octaves; the '
           'paper averaged over a fixed 1 kHz band, which smooths its curves more than ours.',
           '']
    adm = next((fr for fr in files if fr['label'] == 'admittance'), None)
    if adm is not None:
        res, L = adm['lines'][0]['res'], adm['lines'][0]['res'].lines[0]
        out += ['**Unnamed admittance against the violins** (m: Fig 6 test violin, Eq 19; '
                'range: Fig 17b six violins; spacing: Fig 7; mass: Fig 8; Re⟨Y⟩: Fig 5). "×2?" '
                'judges our point value; "in?" asks whether the paper\'s value lies inside our '
                '16–84 % interval (≥ / ≤: an interval open at one end):', '',
                '| band (Hz) | regime | m [16–84 %] | Fig 6 | ×2? | in? | Fig 17b | 1/n [16–84 %] (Hz) '
                '| Fig 7 | ×2? | in? | M (kg) | Fig 8 | ×2? | Re⟨Y⟩ | Fig 5 | ×2? |',
                '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
        tally = collections.Counter()
        for k, fc in enumerate(res.fc):
            nom = min(WL_VIOLIN, key=lambda f: abs(math.log(f / fc)))
            if (abs(math.log(nom / fc)) > 0.05
                    or L.regime[k] not in VARIANCE + ('separate',)):
                continue
            m6, sp7, m8, rng = WL_VIOLIN[nom]
            with np.errstate(divide='ignore', invalid='ignore'):
                sp = 1 / L.n[k]
                sp_lo, sp_hi = 1 / L.n_hi[k], 1 / L.n_lo[k]
                sp_txt = interval(sp, sp_lo, sp_hi)
                if np.isfinite(L.n[k]) and np.isinf(L.n_hi[k]):
                    sp_txt = f'≤ {fmt(sp_hi, 2)}'
            rey = _interp_log(WL_VIOLIN_REY, fc)
            v = [_verdict(L.m[k], m6), _verdict(sp, sp7), _verdict(L.M[k], m8),
                 _verdict(L.Y_dir[k].real, rey)]
            cover = ('–' if not np.isfinite(L.m_lo[k]) else
                     'yes' if L.m_lo[k] <= m6 <= L.m_hi[k] else 'no')
            sp_cover = ('–' if np.isnan(sp_lo) or np.isnan(sp_hi) else
                        'yes' if sp_lo <= sp7 <= sp_hi else 'no')
            v += [cover, sp_cover]
            for name, x in zip(('m', 'spacing', 'mass', 'Re<Y>', 'm in interval',
                                'spacing in interval'), v):
                if x != '–':
                    tally[(name, x)] += 1
            out.append(f'| {nom} | {L.regime[k]} | {interval(L.m[k], L.m_lo[k], L.m_hi[k])} | '
                       f'{m6:g} | {v[0]} | {cover} | {rng[0]:g}–{rng[1]:g} | {sp_txt} | {sp7:g} | '
                       f'{v[1]} | {sp_cover} | {fmt(L.M[k], 2)} | {m8:g} | {v[2]} | '
                       f"{fmt(L.Y_dir[k].real, 2)} | {fmt(rey, 2) if rey else '–'} | {v[3]} |")

        def share(q):
            return f"{tally[(q, 'yes')]}/{tally[(q, 'yes')] + tally[(q, 'no')]}"
        out += ['', 'Within a factor of 2 (point values): ' + '; '.join(
            f'{q} {share(q)}' for q in ('m', 'spacing', 'mass', 'Re<Y>')) + '. The paper\'s value '
            f"inside our interval: m {share('m in interval')}; spacing "
            f"{share('spacing in interval')}.", '']
    gtr = next((fr for fr in files if fr['label'] == 'guitar'), None)
    if gtr is not None:
        res, L = gtr['lines'][0]['res'], gtr['lines'][0]['res'].lines[0]
        out += ['**Guitar against the paper\'s guitars** (Re⟨Y⟩: Fig 16c, two guitars; Q: '
                'Fig 13c, 24 guitars, the spread at that frequency). The paper gives no m, '
                'spacing or mass for its guitars.', '',
                '| band (Hz) | regime | Re⟨Y⟩ | Fig 16c | ×2? | η | Q = 1/η | Fig 13c Q | in range? |',
                '|---|---|---|---|---|---|---|---|---|']
        tally = collections.Counter()
        for k, fc in enumerate(res.fc):
            if L.regime[k] not in VARIANCE + ('separate',) or not 400 <= fc <= 4200:
                continue
            lo_ = _interp_log({f: v[0] if v[0] < v[1] else v[1] for f, v in WL_GUITAR_REY.items()}, fc)
            hi_ = _interp_log({f: max(v) for f, v in WL_GUITAR_REY.items()}, fc)
            y = L.Y_dir[k].real
            ok = '–' if lo_ is None else ('yes' if lo_ / 2 <= y <= hi_ * 2 else 'no')
            qlo = _interp_log({f: v[0] for f, v in WL_GUITAR_Q.items()}, fc)
            qhi = _interp_log({f: v[1] for f, v in WL_GUITAR_Q.items()}, fc)
            q = 1 / L.eta[k] if L.eta[k] > 0 else float('nan')
            inq = '–' if qlo is None or not np.isfinite(q) else ('yes' if qlo <= q <= qhi else 'no')
            for name, x in (('Re<Y>', ok), ('Q', inq)):
                if x != '–':
                    tally[(name, x)] += 1
            out.append(f"| {fc:.0f} | {L.regime[k]} | {fmt(y, 2)} | "
                       f"{'–' if lo_ is None else f'{lo_:.2g}–{hi_:.2g}'} | {ok} | "
                       f"{fmt(L.eta[k], 2)} | {fmt(q, 2)} | "
                       f"{'–' if qlo is None else f'{qlo:.0f}–{qhi:.0f}'} | {inq} |")
        out += ['', 'Guitar: Re⟨Y⟩ within a factor of 2 of the two curves in '
                f"{tally[('Re<Y>', 'yes')]}/{tally[('Re<Y>', 'yes')] + tally[('Re<Y>', 'no')]} "
                f"bands; Q inside the 24 guitars' spread in {tally[('Q', 'yes')]}/"
                f"{tally[('Q', 'yes')] + tally[('Q', 'no')]}.", '']
    return out


def section_instruments(files, fig):
    """Instrument admittances and the ruler against Woodhouse & Langley (2012)."""
    out = ['## Instrument admittances and the ruler', '',
           "Point lines only, 'statistical', 'undecided' and 'separate' bands (and "
           "'under-resolved' in the tables). The files carry no unit "
           'string; the calibrated admittances (file name marks them calibrated) are read as '
           "(m/s)/N for the mass. Columns: regime, η, m [16–84 %], spacing 1/n (Hz), "
           'M (kg) [16–84 %], Re⟨Y⟩ ((m/s)/N).', '']
    for fr in files:
        if not any(w in fr['label'] for w in INSTRUMENTS) and 'ruler' not in fr['label']:
            continue
        for x in fr['lines']:
            res, L = x['res'], x['res'].lines[0]
            if L.kind != 'point':
                continue
            name = fr['label'] + (f" {x['name']}" if len(fr['lines']) > 1 else '')
            out += [f'### {name}', '',
                    f"{L.kind} ({fmt(L.kind_fraction, 3)}), measured as {L.measurement_type}, "
                    f"range {x['range'][0]:.0f}–{x['range'][1]:.0f} Hz; {regime_counts(L)}."
                    + (f' No mass: {L.mass_reason}.' if L.mass_reason else ''), '',
                    '| band (Hz) | regime | η | m | 1/n (Hz) | M (kg) | Re⟨Y⟩ |',
                    '|---|---|---|---|---|---|---|']
            for k in range(res.fc.size):
                if L.regime[k] not in VARIANCE + ('separate', 'under-resolved'):
                    continue
                with np.errstate(divide='ignore', invalid='ignore'):
                    sp = interval(1 / L.n[k], 1 / L.n_hi[k], 1 / L.n_lo[k])
                    if np.isfinite(L.n[k]) and np.isinf(L.n_hi[k]):
                        sp = f'≤ {fmt(1 / L.n[k], 2)}'
                out.append(f'| {res.fc[k]:.0f} | {L.regime[k]} | {fmt(L.eta[k], 2)} | '
                           f'{interval(L.m[k], L.m_lo[k], L.m_hi[k])} | {sp} | '
                           f'{interval(L.M[k], L.M_lo[k], L.M_hi[k])} | {fmt(L.Y_dir[k].real, 2)} |')
            out.append('')

    def open_below(selected):
        n_var = n_und = n_open = 0
        for fr in files:
            if not selected(fr['label']):
                continue
            for x in fr['lines']:
                L = x['res'].lines[0]
                if L.kind != 'point':
                    continue
                var = np.isin(L.regime, VARIANCE)
                n_var += int(var.sum())
                n_und += int(np.sum(np.asarray(L.regime) == 'undecided'))
                n_open += int(np.sum(var & (L.m_lo == 0)))
        return f"{n_und}/{n_var} 'undecided' ({n_open} open below the grid, m_lo = 0)"
    out += ["Bands with a variance m ('statistical' or 'undecided') that are 'undecided' (the "
            f"interval reaches below {ov.SEPARATE_M:g}), and of them those open below the "
            "tables' grid (shown as 0): "
            f"instrument and ruler point lines {open_below(lambda s: any(w in s for w in INSTRUMENTS) or 'ruler' in s)}; "
            f'every point line of every file {open_below(lambda s: True)}.', '']
    out += section_wl(files)
    out += [f'![instruments]({fig})', '']
    return out


KIND_BAND = (500.0, 8000.0)
"""The narrower range the kind is also judged over, inside each line's analysis range."""

KIND_RUNS = (('auto', 'analysis'), ('acc', 'analysis'), ('vel', 'analysis'),
             ('auto', 'band'), ('acc', 'band'), ('vel', 'band'))


def kind_variants(files):
    """The point fraction of every line whose kind the file name states, type forced.

    Each such line is estimated again (no band decay, no fit, its time record
    as before) with ``measurement_type`` 'auto', 'acc' and 'vel', over its
    analysis range and over ``KIND_BAND`` clipped to it. 'dsp' is not run:
    its ``Re Y`` is ``-omega**2`` times that of 'acc', which mirrors the
    fraction about one half, and the kind vote is symmetric about one half.
    Returns one dict per line: label, name, the kind by name, the fit type,
    and per ``KIND_RUNS`` entry ``(kind_fraction, type used, kind)``.
    """
    out = []
    for fr in files:
        for x in fr['lines']:
            by_name = expected_kind(fr['label'], x['name'], len(fr['lines']))
            if by_name == 'not stated':
                continue
            lo, hi = x['range']
            ranges = {'analysis': (lo, hi), 'band': (max(lo, KIND_BAND[0]), min(hi, KIND_BAND[1]))}
            row = {'label': fr['label'], 'name': x['name'], 'by_name': by_name,
                   'fit_type': x['fit_info'][0] if x['fit_info'] else ''}
            for mt, rng in KIND_RUNS:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    res = ov.estimate_overlap(x['tf'], x['ch'], measurement_type=mt,
                                              frf_kind='auto', bands='third-octave',
                                              f_range=ranges[rng], time_data=x['td'])
                L = res.lines[0]
                row[(mt, rng)] = (float(L.kind_fraction), L.measurement_type, L.kind)
            out.append(row)
    return out


def section_kind_variants(rows):
    """The point fraction of the lines named point or transfer, by forced type and range."""
    head = {'analysis': 'analysis range', 'band': f'{KIND_BAND[0] / 1000:g}–{KIND_BAND[1] / 1000:g} kHz'}
    out = ['### The kind with the type forced', '',
           'The lines whose file name states the kind, estimated again with the measured-as type '
           f"'auto', 'acc' and 'vel', over the analysis range and over {head['band']} (clipped to "
           'the analysis range). Each cell: the range of the point fraction over the file\'s '
           'lines, then how many lines the estimator classed point (a fraction ≥ '
           f"{ov.POINT_FRACTION} or ≤ {1 - ov.POINT_FRACTION:.1f}); for 'auto' also the type it "
           'resolved to. "Fit type": the type the peak fits support (Reference A).', '',
           '| label | by name | lines | fit type | ' + ' | '.join(
               f'{mt}, {head[rng]}' for mt, rng in KIND_RUNS) + ' |',
           '|---|---|---|---|' + '---|' * len(KIND_RUNS)]
    for label in dict.fromkeys(r['label'] for r in rows):
        sel = [r for r in rows if r['label'] == label]
        fits = collections.Counter(r['fit_type'] or 'none' for r in sel)
        cells = []
        for key in KIND_RUNS:
            fr_ = np.array([r[key][0] for r in sel])
            npt = sum(r[key][2] == 'point' for r in sel)
            cell = f'{fr_.min():.2f}–{fr_.max():.2f}, point {npt}/{len(sel)}'
            if key[0] == 'auto':
                types = collections.Counter(r[key][1] for r in sel)
                cell += ' (' + ', '.join(f'{k} {n}' for k, n in types.items()) + ')'
            cells.append(cell)
        out.append(f"| {label} | {sel[0]['by_name'].split()[0]} | {len(sel)} | "
                   f"{', '.join(f'{k} {n}' for k, n in fits.items())} | " + ' | '.join(cells) + ' |')
    for by_name in ('point by name', 'transfer by name'):
        sel = [r for r in rows if r['by_name'] == by_name]
        if not sel:
            continue
        right = 'point' if by_name.startswith('point') else 'transfer'
        out += ['', f'{by_name.capitalize()} ({len(sel)} lines), classed {right}: ' + '; '.join(
            f'{mt}, {head[rng]} {sum(r[(mt, rng)][2] == right for r in sel)}/{len(sel)}'
            for mt, rng in KIND_RUNS) + '.']
    out.append('')
    return out


def section_fractions(files, rows, fig, variants):
    """Threshold tuning: the point fraction over all lines, and with the type forced."""
    out = ['## Threshold tuning', '',
           f'`POINT_FRACTION` = {ov.POINT_FRACTION}. The fraction of bins with Re Y > 0 over the '
           "analysis range, for the type 'auto' resolved to, every line; \"by name\" is what the "
           'file name states (H11 / H22, a calibrated admittance: point; H12: transfer).', '',
           '| group | lines | fractions (sorted) |', '|---|---|---|']
    for g in ('point by name', 'transfer by name', 'not stated'):
        sel = sorted(r['fraction'] for r in rows if r['expected'] == g)
        if sel:
            out.append(f"| {g} | {len(sel)} | {', '.join(f'{v:.2f}' for v in sel)} |")
    out += ['', 'Lines that read point, by fraction: ' + ', '.join(
        f"{r['label']} {r['name']} {r['fraction']:.3f}" for r in sorted(
            rows, key=lambda r: -r['fraction']) if r['fraction'] >= 0.8) + '.', '',
        f'Peak prominence (unchanged): `PEAK_PROMINENCE` = {PEAK_PROMINENCE} of the local rms '
        f'√P (−30 dB), and a width at half prominence of at least '
        f'max(1, {PEAK_MIN_WIDTH_FRACTION}·hw_bins) bins; with a time record also 3× the '
        "noise floor's rms |Y|.", '']
    out += section_kind_variants(variants)
    out += [f'![point fractions]({fig})', '']
    return out


def section_alpha(files):
    """α diagnostics from the fitted modal constants."""
    out = ['## α diagnostics', '',
           "`alpha_fit` per line with at least 4 fitted modes (mean(c²)/mean(c)² for a point "
           'FRF, √(mean(c⁴)/mean(c²)²) for a transfer FRF, c = a·cos φ; 16–84 % bootstrap). '
           'Gaussian mode shapes give 3 in both forms. Never applied.', '',
           '| label | line | kind | modes | α_fit [16–84 %] | fit source |', '|---|---|---|---|---|---|']
    vals = collections.defaultdict(list)
    for fr in files:
        for x in fr['lines']:
            L = x['res'].lines[0]
            if L.alpha_fit_modes >= 4 and np.isfinite(L.alpha_fit):
                vals[L.kind].append(L.alpha_fit)
                out.append(f"| {fr['label']} | {x['name']} | {L.kind} | {L.alpha_fit_modes} | "
                           f"{fmt(L.alpha_fit, 3)} [{fmt(L.alpha_fit_lo, 3)}, "
                           f"{fmt(L.alpha_fit_hi, 3)}] | {x['fit_source']} |")
    out.append('')
    for kind, v in vals.items():
        out.append(f'- {kind}: {len(v)} lines, median α_fit {np.median(v):.2f} '
                   f'(16–84 % {np.percentile(v, 16):.2f}–{np.percentile(v, 84):.2f}).')
    out.append('')
    return out


def section_timings(rows):
    """Native timings against the spec's budgets."""
    out = ['## Timings', '',
           'Native CPython on this machine, best of 3 (5 for the short calls), wall clock. The '
           'pyodide budgets are measured in plan 2.', '',
           '| what | size | settings | time (s) | budget (s) | |', '|---|---|---|---|---|---|']
    for what, size, settings, t, budget in rows:
        out.append(f"| {what} | {size} | {settings} | {t:.3f} | {budget:g} | "
                   f"{'within' if t <= budget else 'OVER'} |")
    out.append('')
    return out


HAND = ('summary', 'synthetic', 'reference-b', 'wrong-model', 'findings')


def hand_sections(path):
    """The hand-written sections of an existing report, by name."""
    if not os.path.exists(path):
        return {}
    text = Path(path).read_text(encoding='utf-8')
    out = {}
    for name in HAND:
        m = re.search(rf'<!-- hand:{name} -->\n(.*?)<!-- /hand:{name} -->', text, re.S)
        if m:
            out[name] = m.group(1)
    return out


def hand(name, kept, placeholder):
    """A hand-written section: the kept text, else a placeholder."""
    return [f'<!-- hand:{name} -->', kept.get(name, placeholder + '\n').rstrip('\n'),
            f'<!-- /hand:{name} -->', '']


def main(argv=None):
    """Run the validation and write the report and figures."""
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('--data', action='append', required=True, metavar='DIR',
                   help='a folder of .mat/.npy/.dvma files (repeatable)')
    p.add_argument('--out', required=True, help='the markdown report to write')
    p.add_argument('--figures', default=str(REPO / 'dev' / 'overlap' / 'figures'),
                   help='folder for the figures (default dev/overlap/figures)')
    args = p.parse_args(argv)

    import matplotlib
    matplotlib.use('Agg')

    figdir = Path(args.figures)
    figdir.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(figdir, Path(args.out).resolve().parent)
    files_found = discover(args.data)
    print('label -> file (stdout only):')
    for path, label, _ in files_found:
        print(f'  {label} -> {path}')

    t_all = time.perf_counter()
    files = []
    for path, label, cal in files_found:
        fr = run_file(path, label, cal)
        files.append(fr)
        print(f"  {label}: {len(fr['lines'])} lines in {fr['seconds']:.1f} s", flush=True)
    t_run = time.perf_counter() - t_all
    variants = kind_variants(files)
    print(f'  kind variants: {len(variants)} lines', flush=True)
    times = timings(files_found)

    for fr in files:
        if fr['label'] == 'beam':
            fr['beam_modes'], fr['beam_law'] = beam_modes(fr)
    figs = {}
    for fr in files:
        name = f"overlap-{slug(fr['label'])}.png"
        figure(fr, figdir / name)
        figs[fr['label']] = f'{rel}/{name}'
    a_rows = reference_a_rows(files)
    figure_reference_a(a_rows, figdir / 'overlap-reference-a.png')
    frac_rows = [{'label': fr['label'], 'name': x['name'],
                  'fraction': x['res'].lines[0].kind_fraction,
                  'expected': expected_kind(fr['label'], x['name'], len(fr['lines']))}
                 for fr in files for x in fr['lines']]
    figure_fractions(frac_rows, figdir / 'overlap-point-fractions.png')
    figure_ensemble(files, figdir / 'overlap-ensemble.png')
    figure_instruments(files, figdir / 'overlap-instruments.png')
    beam = next((fr for fr in files if fr['label'] == 'beam'), None)
    if beam is not None:
        figure_beam(beam, figdir / 'overlap-beam-spacing.png')

    kept = hand_sections(args.out)
    out = ['# Overlap estimator: validation on lab data', '',
           f'{time.strftime("%Y-%m-%d")}. `pydvma.overlap` (experimental), estimator version '
           f'{ov.ESTIMATOR_VERSION}. Written by `dev/overlap/validate.py`; the summary, the '
           'synthetic acceptance quote and the findings are written by hand. The data are '
           'untracked and are named here only by generic labels.', '']
    out += ['## Summary for the maintainer', '']
    out += hand('summary', kept, '(to be written after reading the results)')
    out += ['## How it was run', '',
            "- Every line: `estimate_overlap(tf, ch, measurement_type='auto', frf_kind='auto', "
            "bands='third-octave', band_decay=True, f_range=<analysis range>, "
            'time_data=<impulse record or None>, modal_data=<fit or None>)`.',
            '- Analysis range: from the lowest third-octave band holding `MIN_BAND_BINS` = '
            f'{ov.MIN_BAND_BINS} bins (32·Δf/0.2316, at least 20 Hz) to an upper limit read by '
            'eye from |H| and the signs of Re H and Im H (keyboard 5 kHz, banjo head 10 kHz, '
            'cellos 10 kHz, the unnamed admittance 5 kHz, ruler 5 kHz, beam 10 kHz; others '
            '0.45·fs), and below any constant fill at the top of the axis. The default range '
            'of `estimate_overlap` is also run, for the datasets table.',
            '- Time records: passed only when the force channel is an impulse (half its energy '
            'in the loudest 1 % of samples). The noise-excited records are not passed: their '
            "tail is response, not a noise floor. One-frame coherences (all 1) are ignored by "
            'the estimator.',
            f'- Reference A: see the module docstring of the script. Fit window fp ± '
            f'max({FIT_HALF_WIDTHS:g}·w, 5·Δf).',
            '- Pooled ensembles: the 4C6 files and the brake pin sets, `pooled=True` with each '
            "line's time record.",
            f"- Constants (shipped): MIN_BAND_BINS {ov.MIN_BAND_BINS}, UNDER_RESOLVED_BINS "
            f"{ov.UNDER_RESOLVED_BINS}, NOISE_MARGIN_DB {ov.NOISE_MARGIN_DB}, COHERENCE_MIN "
            f"{ov.COHERENCE_MIN}, POINT_FRACTION {ov.POINT_FRACTION}, KIND_UNDECIDED_FRACTION "
            f"{ov.KIND_UNDECIDED_FRACTION}, SEPARATE_M {ov.SEPARATE_M}, MASS_MAX_SPREAD "
            f"{ov.MASS_MAX_SPREAD}, MIN_EXPECTED_MODES {ov.MIN_EXPECTED_MODES}, MIN_PEAKS "
            f"{ov.MIN_PEAKS}, MAX_ITER {ov.MAX_ITER}, BOOTSTRAP_DRAWS {ov.BOOTSTRAP_DRAWS}, "
            f"T60_ETA = 3·ln(10)/π = {ov.T60_ETA:.4f}.",
            f'- Run time: {t_run:.0f} s for all files (estimates, fits, pooling), this machine.',
            '']
    out += section_datasets(files)
    out += [''] + section_rules(files)
    out += ['## Synthetic acceptance (Task 11, quoted)', '']
    out += hand('synthetic', kept, '(quoted by hand)')
    out += section_reference_a(files, a_rows, f'{rel}/overlap-reference-a.png')
    out += section_reference_b(files, f'{rel}/overlap-ensemble.png')
    out += hand('reference-b', kept, '(notes written by hand)')
    if beam is not None:
        out += section_beam(beam, f'{rel}/overlap-beam-spacing.png')
    out += section_brake(files)
    out += section_instruments(files, f'{rel}/overlap-instruments.png')
    out += section_fractions(files, frac_rows, f'{rel}/overlap-point-fractions.png', variants)
    out += section_alpha(files)
    out += ['## Wrong-model bias (Task 11)', '']
    out += hand('wrong-model', kept, '(quoted by hand)')
    out += section_timings(times)
    out += ['## Findings and proposals', '']
    out += hand('findings', kept, '(to be written after reading the results)')
    out += ['## Figures, one per file', '',
            'Five panels on a shared log-frequency axis: |Y| (dB, mobility) with the band means '
            'of the direct field; η (● correlation, faded where under-resolved, ○ band decay '
            'where trusted, × fitted modes); m (● variance with 16–84 % whiskers, ○ Re+Im, '
            '× peaks or fit, ^ a lower bound, dashed m = 1); spacing 1/n (● variance, ○ Re+Im, '
            '× peaks, + fitted modes); M (kg). Bands shaded by regime.', '']
    for fr in files:
        out.append(f"- {fr['label']}: ![{fr['label']}]({figs[fr['label']]})")
    out.append('')
    Path(args.out).write_text('\n'.join(out), encoding='utf-8')
    print(f'wrote {args.out} and {len(figs) + 5} figures in {time.perf_counter() - t_all:.0f} s')


if __name__ == '__main__':
    main()
