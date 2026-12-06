# -*- coding: utf-8 -*-
"""Engine ops: stateless compute wrappers around pydvma, host-agnostic.

One module, two hosts. In the browser the pyodide engine worker
(``webui/src/lib/worker/engine.worker.ts``) imports this from the
installed pydvma wheel and answers the app's ``{id, op, payload}``
requests; locally ``pydvma.engine_host`` answers the same ops over the
``/engine`` websocket in ordinary CPython. Every op is a plain function
taking JSON-marshallable scalars plus flat float64 arrays and returning
a dict of arrays — or, where the op is inherently plural, a LIST of
such dicts (``calc_bla`` returns one entry per excitation) — no state
survives between calls, so both hosts stay stateless.

Array boundary convention (matches the JS ``NpyArray`` convention in
``src/lib/codec/npy.ts``): every array crosses as

    {'shape': [...], 'data': <flat float64, row-major>, 'complex': bool}

Real arrays ravel; complex arrays interleave ``[re, im, re, im, ...]``. The
JS side has one uniform decoder for both. Maths always runs here in pydvma —
never reimplemented in JS.

One piece of state exists, and it only saves time: the overlap ops keep the
last ``OverlapResult`` they computed (``_OVERLAP_CACHE``, keyed by a hash of
the whole request apart from the band and line asked about), so asking for
a band's evidence right after the estimate does not repeat it. A miss, or a
fresh host, just recomputes the same answer.
"""
import dataclasses
import hashlib
import inspect
import json
import io
import os
import tempfile

import numpy as np
import scipy.io
import pydvma as dvma
from pydvma import _exchange, analysis, container, datastructure, modal

try:
    import peakutils as _pu
except Exception:                       # pragma: no cover - peakutils ships in the wheel
    _pu = None


# --- mid-compute progress (round-11 P7) -------------------------------------
#
# The worker request/response protocol is strict — a busy worker cannot RECEIVE
# a message — but it can still POST one. So the long CWT paths report progress
# by calling out through a hook the worker installs once at boot
# (`set_progress_hook`), which posts a `{type:'progress', callId, done, total}`
# frame to the main thread. Nothing pyodide-specific is imported here: the hook
# is just a callable handed in from JS (a `JsProxy` in the browser, a plain
# function under native pytest), so this module still imports and runs
# unchanged under CPython — where the hook is simply never installed.
_progress_hook = None


def set_progress_hook(fn=None):
    """Install (or clear, with ``None``) the mid-compute progress callback.

    Called by ``engine.worker.ts`` ONCE after ``pyimport('pydvma.engine')``, with a JS
    function of ``(done, total)``. The worker arms/disarms it per request (it
    stamps the frames with the active call id and throttles them to ~10 Hz), so
    glue itself neither knows nor cares which call is running — it just passes
    the hook to whichever pydvma function accepts a ``progress_callback``.

    The hook runs on the transform's hot loop (once per wavelet scale), so it
    must be cheap and must not raise.

    Anything NOT CALLABLE clears the hook. That is not defensive padding: JS
    ``null`` crosses the FFI as a ``JsNull`` proxy, which is **not** ``None``
    (the same trap `_opt_float` guards), so a plain ``fn is None`` test would
    store it and the transform would then die mid-run with "'JsNull' object is
    not callable" — after the user had already waited for it.
    """
    global _progress_hook
    _progress_hook = fn if callable(fn) else None
    return None


def _accepts_kw(fn, name):
    """True when ``fn``'s signature takes a keyword named ``name``.

    The old-wheel probe: the browser can be running a CACHED engine wheel that
    predates a keyword this glue would like to pass, and passing it blind would
    raise ``TypeError`` for a purely optional extra. Unknown signatures (C
    functions, exotic wrappers) report False — the conservative answer.
    """
    try:
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError):     # pragma: no cover - builtin/C callables
        return False


def _default_kw(fn, name, fallback):
    """``fn``'s declared default for keyword ``name``, or ``fallback``.

    Lets a size preflight reproduce what a transform WILL do without
    duplicating its constants — read the default rather than copy it, so the
    two cannot drift apart on a later edit. Unknown signatures and
    no-default parameters both yield ``fallback``.
    """
    try:
        p = inspect.signature(fn).parameters.get(name)
    except (TypeError, ValueError):     # pragma: no cover - builtin/C callables
        return fallback
    if p is None or p.default is inspect.Parameter.empty:
        return fallback
    return p.default


def _progress_kw(fn):
    """``{'progress_callback': hook}`` when one is installed AND ``fn`` takes it.

    Empty dict otherwise, so the call is byte-for-byte the pre-P7 call under
    native pytest (no hook) and against an engine wheel too old to know the
    keyword (no ``progress_callback`` parameter).
    """
    if _progress_hook is None or not _accepts_kw(fn, 'progress_callback'):
        return {}
    return {'progress_callback': _progress_hook}


# --- packed calls from the browser worker ------------------------------------
#
# The pyodide worker does not hand an op its payload as JS objects any more:
# it sends the payload as JSON text plus the raw bytes of every typed array
# (``webui/src/lib/worker/pack.ts``), and `_call_packed` rebuilds the keyword
# arguments here. pyodide converts each JS number with one JS function, which
# Safari 27.2's JIT miscompiles once it is hot: from then on a double crosses
# as the low 32 bits of its bit pattern (246.82 -> 1889785610, 10000.0 -> 0).
# ``np.asarray`` on a typed-array proxy calls it once per element, so the
# first big call poisoned it and every later array and scalar was garbage
# (4C6 lab, 2026-11). JSON text is parsed by Python and the arrays are a
# single byte copy, so no JS number is converted at all.

_BUF_KEY = '__pydvma_buf__'
_NUM_KEY = '__pydvma_num__'
_NON_FINITE = {'nan': float('nan'), 'inf': float('inf'), '-inf': float('-inf')}


def _unpack_payload(obj, bufs):
    """Rebuild a payload packed by the worker's ``packPayload``.

    ``obj`` is the parsed JSON. A ``{"__pydvma_buf__": k, "dtype": d,
    "length": n}`` placeholder becomes a writable 1-D numpy array of dtype
    ``d`` read from ``bufs[k]``, an object with a ``to_bytes()`` method (a
    pyodide ``JsProxy`` of a ``Uint8Array``) or a bytes-like object; a
    ``{"__pydvma_num__": ...}`` placeholder becomes NaN or ±inf. Dicts and
    lists are rebuilt recursively; other values are returned as they are.

    Raises:
        ValueError: a buffer's byte length does not match its declared
            length and dtype.
    """
    if isinstance(obj, dict):
        if _BUF_KEY in obj:
            buf = bufs[int(obj[_BUF_KEY])]
            raw = buf.to_bytes() if hasattr(buf, 'to_bytes') else bytes(buf)
            dtype = np.dtype(obj['dtype'])
            n = int(obj['length'])
            if len(raw) != n * dtype.itemsize:
                raise ValueError('packed buffer {} holds {} bytes; {} x {} expected'.format(
                    obj[_BUF_KEY], len(raw), n, dtype))
            # bytearray: a writable copy, as np.asarray used to give the ops.
            return np.frombuffer(bytearray(raw), dtype=dtype)
        if _NUM_KEY in obj and len(obj) == 1:
            return _NON_FINITE[obj[_NUM_KEY]]
        return {k: _unpack_payload(v, bufs) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_unpack_payload(v, bufs) for v in obj]
    return obj


def _call_packed(op, payload_json, bufs):
    """Run engine op ``op`` on a payload packed by the browser worker.

    ``payload_json`` is the keyword arguments as JSON text with
    placeholders for the arrays, and ``bufs`` their bytes (see
    `_unpack_payload`). Returns what the op returns.

    Raises:
        AttributeError: ``op`` is not a public function of this module.
    """
    if not isinstance(op, str) or op.startswith('_'):
        raise AttributeError('not an engine op: {!r}'.format(op))
    fn = globals().get(op)
    if not (inspect.isfunction(fn) and fn.__module__ == __name__):
        raise AttributeError('not an engine op: {!r}'.format(op))
    kwargs = _unpack_payload(json.loads(payload_json), bufs)
    return fn(**kwargs)


def _arr(a):
    """Marshal a numpy array to the flat ``{shape, data, complex}`` dict.

    Real arrays are ravelled to float64. Complex arrays are flattened with
    real/imag interleaved (``flat[0::2]=re``, ``flat[1::2]=im``) so the JS
    decoder reads pairs — the same layout ``codec/npy.ts`` uses for ``<c16``.
    """
    a = np.asarray(a)
    if np.iscomplexobj(a):
        flat = np.empty(a.size * 2, dtype=np.float64)
        r = a.ravel()
        flat[0::2] = r.real
        flat[1::2] = r.imag
        return {'shape': list(a.shape), 'data': flat, 'complex': True}
    return {'shape': list(a.shape),
            'data': np.asarray(a, dtype=np.float64).ravel(),
            'complex': False}


def _opt_float(v):
    """Optional float from a JS scalar: ``None`` for absent / null / non-numeric.

    JS sends an unset control as ``undefined`` (pyodide -> ``None``), but a
    nested payload can also deliver a ``JsNull`` proxy, which is NOT ``None``
    and raises on ``float()``. Both must read as "not set", and so must a NaN
    (an empty number input coerced with ``+``).
    """
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


def _f_range(f_min, f_max):
    """Optional CWT ``(f_min, f_max)`` band from two independent JS controls.

    Returns ``None`` when NEITHER bound is set (the engine's automatic band),
    otherwise a pair in which the unset side stays ``None`` — pydvma fills that
    side with its own automatic value, so a LONE lower bound is meaningful
    instead of being dropped (which is what used to happen: both boxes had to
    be filled before either took effect).
    """
    lo, hi = _opt_float(f_min), _opt_float(f_max)
    if lo is None and hi is None:
        return None
    return (lo, hi)


def _settings(fs, channels):
    """Minimal MySettings for reconstructing a TimeData (mock driver)."""
    return dvma.MySettings(channels=int(channels), fs=float(fs), device_driver='mock')


def _time_data(time_axis, time_data, n_channels, fs):
    """Rebuild a pydvma ``TimeData`` from flat JS arrays.

    JS sends ``time_data`` as a FLAT float64 buffer plus ``n_channels``; it is
    reshaped to ``(N_samples, n_channels)`` row-major (pydvma's convention),
    with ``time_axis`` a length-``N_samples`` vector.
    """
    ta = np.asarray(time_axis, dtype=np.float64)
    td = np.asarray(time_data, dtype=np.float64).reshape(-1, int(n_channels))
    return datastructure.TimeData(ta, td, _settings(fs, td.shape[1]))


def calc_fft(time_axis, time_data, n_channels, fs, window):
    """FFT of every channel. Returns freq_axis (Nf,) and freq_data (Nf, Nc) complex."""
    td = _time_data(time_axis, time_data, n_channels, fs)
    fd = analysis.calculate_fft(td, window=(window or None))
    return {'freq_axis': _arr(fd.freq_axis), 'freq_data': _arr(fd.freq_data)}


def calc_psd(time_axis, time_data, n_channels, fs, window, n_frames):
    """Auto-power SPECTRUM (real) + coherence matrix Cxy + the window's ENBW.

    The returned ``psd`` is the diagonal of the cross-spectrum matrix,
    ``real(einsum('iif->if', Pxy))`` -> (Nc, Nf) — a power SPECTRUM in
    ``unit**2`` (scipy ``scaling='spectrum'``), NOT a density: its level
    scales with the frequency resolution. ``enbw`` is the window's
    effective noise bandwidth in Hz, so a caller wanting a true
    ``unit**2/Hz`` density divides by it. Cxy is (Nc, Nc, Nf) and is a
    normalised ratio, unaffected by either scaling. Defaults to a Hann
    window when none is given.

    Engine guard: the shipped pyodide wheel (pydvma 1.5.0) builds the
    per-segment windows inside ``calculate_cross_spectrum_matrix`` via a
    ``sliding_window_view`` whose *nominal* size is
    ``Nc * (N_samples - nperseg + 1) * nperseg``. On the 32-bit WASM engine
    numpy rejects that view with "array is too big" for a large ``nperseg``
    on a long, high-rate record (e.g. a 2 s, 44.1 kHz capture at a fine Δf) —
    an opaque failure the user cannot act on. We catch that specific overflow
    and re-raise a clear, actionable message so ONE oversized set surfaces a
    named error while the other sets still compute (the JS ``calcPsd`` runs
    each set independently). Upstream (repo) pydvma now strides directly to
    the decimated windows and no longer overflows, so this branch is inert
    once a wheel with that fix ships — no fixed size cap is imposed here that
    would over-block the fixed engine.
    """
    td = _time_data(time_axis, time_data, n_channels, fs)
    try:
        cs = analysis.calculate_cross_spectrum_matrix(
            td, window=(window or 'hann'), N_frames=int(n_frames))
    except (ValueError, MemoryError) as e:
        msg = str(e).lower()
        if isinstance(e, MemoryError) or 'too big' in msg or 'maximum possible size' in msg:
            n_samples = int(td.time_data.shape[0])
            raise ValueError(
                'PSD at this resolution needs too large an internal buffer for '
                'the browser engine ({} samples × {} averaging frames). '
                'Use a coarser Δf (fewer or shorter frames).'.format(
                    n_samples, int(n_frames))
            ) from e
        raise
    psd = np.real(np.einsum('iif->if', cs.Pxy))
    # `enbw` is what turns this power SPECTRUM into a spectral DENSITY:
    # `density = psd / enbw` (see `CrossSpecData.enbw_hz`). Returned so the
    # frequency view can offer both quantities from ONE compute rather than
    # re-deriving the window client-side.
    return {'freq_axis': _arr(cs.freq_axis), 'psd': _arr(psd), 'Cxy': _arr(cs.Cxy),
            'enbw': float(getattr(cs, 'enbw_hz', 0.0) or 0.0)}


def calc_tf(time_axis, time_data, n_channels, fs, ch_in, window, n_frames):
    """Transfer function from input channel ``ch_in`` to every output channel.

    Returns tf_data (Nf, N_out) complex and coherence (Nf, N_out). pydvma's
    ``calculate_tf`` always populates ``tf_coherence``; the ``None`` guard
    below is harmless defence, not a case that occurs in practice.
    """
    td = _time_data(time_axis, time_data, n_channels, fs)
    tf = analysis.calculate_tf(
        td, ch_in=int(ch_in), window=(window or None), N_frames=int(n_frames))
    coh = None if tf.tf_coherence is None else _arr(tf.tf_coherence)
    return {'freq_axis': _arr(tf.freq_axis), 'tf_data': _arr(tf.tf_data), 'coherence': coh}


def calc_sono(time_axis, time_data, n_channels, fs, ch, nperseg, noverlap,
              method='stft', voices_per_octave=16, w0=6.0, f_min=None, f_max=None):
    """Sonogram of a single channel ``ch`` — STFT (default) or CWT.

    ``method='stft'`` (default, unchanged behaviour): a Hann STFT where the
    coupled-resolution control maps to ``nperseg=nFft`` and
    ``noverlap=nFft//2`` on the JS side.

    ``method='cwt'``: a complex Morlet continuous wavelet transform
    (``analysis.calculate_cwt``) over ``voices_per_octave`` log-spaced
    frequencies with non-dimensional frequency ``w0``. ``nperseg``/``noverlap``
    are IGNORED (the wavelet has no fixed window); ``f_min`` / ``f_max`` (Hz)
    override the default band and are INDEPENDENT — either one alone narrows
    its own side while the other keeps pydvma's automatic value (``_f_range``;
    a lone bound used to be dropped). The CWT image is returned
    on its NATIVE LOG-spaced frequency grid (``uniform_freq=False``): the heat
    renderer now maps each frequency VALUE (not row-index) to a pixel through the
    chosen axis scale and binary-searches the nearest bin, so it places and
    labels a non-uniform grid correctly — and a log-y display then shows the
    wavelet's full low-frequency detail (previously a uniform resample threw
    that detail away for the display).

    Either way ``sono_data`` is returned as a real magnitude image (Nf, Nt) —
    ``abs`` of the complex transform for channel ``ch`` — plus its two axes.
    That is what the heat display needs; `calc_sono_full` returns the same
    transform as the COMPLEX multi-channel cube a stored ``SonoData`` holds.

    Engine guards:
    - STFT: the shipped pyodide wheel (pydvma 1.5.0) segments inside
      ``scipy.signal.spectrogram`` → ``sliding_window_view``, whose NOMINAL
      size ``Nc * (N_samples - nperseg + 1) * nperseg`` overflows the 32-bit
      WASM ``2**31-1`` byte ceiling for a large ``nperseg`` on a long,
      high-rate record (e.g. a 2 s, 44.1 kHz capture at nFFT=4096 — a ~2.75 GB
      nominal view). We catch that specific overflow and re-raise a clear
      message. Repo pydvma now strides directly to the decimated windows and no
      longer overflows (``analysis._spectrogram_complex_lowmem``), so this
      branch is inert once a wheel with that fix ships.
    - CWT: ``analysis.calculate_cwt`` only exists in a wheel that shipped the
      CWT feature. Against a STALE wheel (no ``calculate_cwt``) we raise a clear
      "engine wheel too old" message instead of an opaque ``AttributeError``.

    Only channel ``ch`` is transformed: the app sends the whole set (every
    calc op takes the set's time data as it is), but the image is of one
    channel, and transforming all of them cost a complex cube per channel
    for nothing — for an 8 channel, 150 s, 48 kHz record at nFFT 512, 2.3 GB
    of working memory and 0.9 s, against 0.5 GB and 0.1 s for its one
    channel (measured 2026-11-09). The image is the same to float precision
    (a batched FFT's summation order depends on the batch width, as in
    `calc_sono_full`).
    An out-of-range ``ch`` still raises ``IndexError``.

    The CWT branch also reports PROGRESS while it runs (one frame per wavelet
    scale of the one channel) when the worker has installed a hook — see
    `set_progress_hook`. The STFT branch has no such loop and stays silent.
    """
    y = np.asarray(time_data, dtype=np.float64).reshape(-1, int(n_channels))
    one = np.ascontiguousarray(y[:, int(ch)])
    sd = _sono_data(time_axis, one, 1, fs, nperseg, noverlap,
                    method, voices_per_octave, w0, f_min, f_max)
    return {'time_axis': _arr(sd.time_axis), 'freq_axis': _arr(sd.freq_axis),
            'sono_data': _arr(np.abs(sd.sono_data[:, :, 0]))}


def _sono_data(time_axis, time_data, n_channels, fs, nperseg, noverlap,
               method='stft', voices_per_octave=16, w0=6.0, f_min=None, f_max=None):
    """The all-channel complex `SonoData` behind both sonogram ops.

    Shared by `calc_sono` (which reduces it to one channel's magnitude image
    for the heat display) and `calc_sono_full` (which marshals the whole
    complex cube for an honest stored ``SonoData``), so the method dispatch,
    the stale-wheel CWT guard and the 32-bit STFT overflow guard are written
    once and both ops behave identically. See `calc_sono` for the parameter
    semantics; ``method``, ``f_min``/``f_max`` and the progress hook all work
    exactly the same here.
    """
    td = _time_data(time_axis, time_data, n_channels, fs)
    if str(method) == 'cwt':
        if not hasattr(analysis, 'calculate_cwt'):
            raise ValueError(
                'CWT sonogram needs a newer engine: the loaded pydvma wheel has '
                'no calculate_cwt. Reload once builds settle, or fall back to the '
                'STFT method.'
            )
        f_range = _f_range(f_min, f_max)
        return analysis.calculate_cwt(
            td, f_range=f_range, voices_per_octave=int(voices_per_octave),
            w0=float(w0), uniform_freq=False,
            **_progress_kw(analysis.calculate_cwt))
    try:
        return analysis.calculate_sonogram(td, nperseg=int(nperseg), noverlap=int(noverlap))
    except (ValueError, MemoryError) as e:
        msg = str(e).lower()
        if isinstance(e, MemoryError) or 'too big' in msg or 'maximum possible size' in msg:
            n_samples = int(td.time_data.shape[0])
            raise ValueError(
                'Sonogram at this window size needs too large an internal buffer '
                'for the browser engine ({} samples × {}-pt STFT window). '
                'Use a smaller nFFT.'.format(n_samples, int(nperseg))
            ) from e
        raise


def _sono_cube_shape(n_samples, fs, n_chans, nperseg, noverlap, method,
                     voices_per_octave, w0, f_min, f_max):
    """Predict the sonogram cube's ``(n_freq, n_frames, n_chans)`` — no transform.

    Both branches reproduce the grid their transform will build, from the
    parameters alone, so `calc_sono_full` can refuse an over-size request
    BEFORE paying for it:

    - STFT: ``n_freq = nperseg//2 + 1`` one-sided bins, and
      ``1 + (N - nperseg) // (nperseg - noverlap)`` whole segments (zero when
      the record is shorter than one window).
    - CWT: the log-frequency ladder `analysis._cwt_default_frequencies` will
      pick, and the decimated time axis `analysis.calculate_cwt` will keep
      (``ceil(N / ceil(N / max_time_columns))`` columns). ``max_time_columns``
      is read from `calculate_cwt`'s own signature rather than duplicated, so
      the two cannot drift.

    Returns ``(n_freq, n_frames)``, or ``None`` when the prediction cannot be
    made — an engine wheel too old to expose `_cwt_default_frequencies`. A
    ``None`` means "no preflight", never "no limit": the per-channel
    `_morlet_cwt_1d` / STFT guards inside the transform still fire, just later
    and one channel at a time.
    """
    n_samples, n_chans = int(n_samples), int(n_chans)
    if str(method) == 'cwt':
        if not hasattr(analysis, '_cwt_default_frequencies'):
            return None
        try:
            freqs = analysis._cwt_default_frequencies(
                float(fs), n_samples, _f_range(f_min, f_max),
                int(voices_per_octave), w0=float(w0))
        except (ValueError, TypeError):
            return None                      # a bad band; the transform reports it
        max_cols = _default_kw(analysis.calculate_cwt, 'max_time_columns', 2000)
        step = 1 if max_cols is None else max(1, int(np.ceil(n_samples / float(max_cols))))
        return len(freqs), len(range(0, n_samples, step))
    nperseg, noverlap = int(nperseg), int(noverlap)
    if nperseg <= 0 or nperseg <= noverlap:
        return None                          # nonsense window; scipy reports it
    n_frames = 0 if n_samples < nperseg else 1 + (n_samples - nperseg) // (nperseg - noverlap)
    return nperseg // 2 + 1, n_frames


def calc_sono_full(time_axis, time_data, n_channels, fs, channels, nperseg, noverlap,
                   method='stft', voices_per_octave=16, w0=6.0, f_min=None, f_max=None):
    """The sonogram as the COMPLEX cube a stored ``SonoData`` holds.

    `calc_sono` returns what the heat display needs — ONE channel, magnitude
    only. pydvma's `datastructure.SonoData` instead stores the full complex
    transform of shape ``(n_freq, n_frames, n_channels)``, which is what the
    ``.dvma`` container writes and what `analysis.calculate_damping_from_sono`
    and any notebook analysis expect. This op exists so the web app can
    materialise an HONEST ``SonoData`` when the user asks a Save to include the
    sonogram: same maths, same settings, complex output, and only the channels
    the user chose to store.

    ``channels`` is the list of source channel indices to keep, in the order
    given; the returned cube's third axis is indexed by POSITION in that list,
    so the app records the list alongside the item (``source_settings
    ['channels']``) and a reader knows which measured channel each plane is.
    Duplicates are allowed (they simply repeat a plane); an index outside the
    source's channel range is refused rather than silently clamped, because a
    mislabelled plane is worse than a failed save.

    COST IS PROPORTIONAL TO ``len(channels)``, NOT to the source's channel
    count. The requested COLUMNS are sliced out of the time payload before the
    transform runs, because the sonogram maths is per-channel independent
    (`calculate_sonogram` strides each column separately; `calculate_cwt` loops
    channels). Transforming all four channels of a 4-channel record and then
    discarding three would cost 4x for a "This channel" include — minutes on a
    30 s x 51.2 kHz CWT. `calc_sono` deliberately does NOT do this: its CWT
    progress total is ``n_channels * n_scales`` and that count is pinned by the
    test suite.

    One honest consequence: the STFT batches its FFT over the channel axis, so
    a NARROWER array sums in a different order and a single-channel cube is not
    BIT-identical to the corresponding plane of the all-channel display image —
    it differs by about one ULP of the image peak (measured ~2e-16 relative;
    pinned in ``tests/test_webui_glue_sono.py``). The CWT loops channels
    independently and stays bit-identical.

    SIZE PREFLIGHT. The cube's bytes are predicted from the parameters
    (`_sono_cube_shape`) and refused above `analysis.CWT_MAX_IMAGE_BYTES` — the
    SAME ceiling and the same "refuse before allocating" discipline as
    `_morlet_cwt_1d`, so it is 768 MiB under the browser engine and 8 GiB when
    `engine_host` raises it for the native one. The check is deliberately made
    against the WHOLE cube rather than one plane: marshalling it peaks at
    roughly three times its size (the complex cube, `_arr`'s interleaved
    float64 copy, and the frame buffer alive together), and that peak is what
    actually breaks. The refusal names the grid and the remedies.

    Everything else — the STFT / CWT dispatch, the in-transform memory guards,
    the CWT progress frames — is `calc_sono`'s behaviour verbatim (both go
    through `_sono_data`). Any refusal, preflight or in-transform, is treated
    by the app as "save without the sonogram" rather than a failed save.

    Args:
        time_axis: source sample times (marshalled 1-D array).
        time_data: source samples, row-major ``(n_samples, n_channels)``.
        n_channels (int): source channel count.
        fs (float): sample rate in Hz.
        channels (list of int): source channel indices to transform and keep.
        nperseg (int): STFT segment length (ignored when ``method='cwt'``).
        noverlap (int): STFT segment overlap (ignored when ``method='cwt'``).
        method (str): ``'stft'`` (default) or ``'cwt'``.
        voices_per_octave (int): CWT log-frequency density.
        w0 (float): CWT non-dimensional Morlet frequency (the wavelet Q).
        f_min (float or None): CWT lower band edge in Hz, or unset.
        f_max (float or None): CWT upper band edge in Hz, or unset.

    Returns:
        dict: ``time_axis``, ``freq_axis`` and a COMPLEX ``sono_data`` of
        shape ``(n_freq, n_frames, len(channels))``, all marshalled.
    """
    chans = [int(c) for c in (channels or [])]
    n_src = int(n_channels)
    bad = [c for c in chans if c < 0 or c >= n_src]
    if not chans:
        raise ValueError('No channels requested for the sonogram.')
    if bad:
        raise ValueError(
            'Sonogram channel(s) {} out of range for a {}-channel '
            'measurement.'.format(bad, n_src))

    # Slice to the requested COLUMNS first — see "COST IS PROPORTIONAL" above.
    # Fancy indexing copies, so the result is C-contiguous and its ravel is the
    # row-major buffer `_time_data` expects; duplicates simply repeat a column.
    y = np.asarray(time_data, dtype=np.float64).reshape(-1, n_src)[:, chans]
    n_keep = len(chans)

    shape = _sono_cube_shape(y.shape[0], fs, n_keep, nperseg, noverlap,
                             method, voices_per_octave, w0, f_min, f_max)
    if shape is not None:
        n_freq, n_frames = shape
        n_bytes = n_freq * n_frames * n_keep * 16
        if n_bytes > analysis.CWT_MAX_IMAGE_BYTES:
            raise ValueError(
                'Saving this sonogram needs too large an image for the '
                'analysis engine: {} frequency bins x {} time frames x {} '
                'channel{} x 16 B = {:.2f} GB, over the {:.2f} GB limit (and '
                'writing it peaks at roughly three times that). Remedies: save '
                'ONE channel instead of all of them, use a coarser nFFT{}, or '
                'save without the sonogram.'.format(
                    n_freq, n_frames, n_keep, '' if n_keep == 1 else 's',
                    n_bytes / 1024 ** 3,
                    analysis.CWT_MAX_IMAGE_BYTES / 1024 ** 3,
                    '' if str(method) != 'cwt' else ' / fewer voices per octave'))

    sd = _sono_data(time_axis, y.ravel(), n_keep, fs, nperseg, noverlap,
                    method, voices_per_octave, w0, f_min, f_max)
    return {'time_axis': _arr(sd.time_axis), 'freq_axis': _arr(sd.freq_axis),
            'sono_data': _arr(sd.sono_data)}


def calc_tf_averaged(sets, ch_in, window):
    """Ensemble-averaged transfer function across several TimeData sets.

    ``sets`` is a LIST of ``{time_axis, time_data, n_channels, fs}`` dicts —
    one per measurement in the ensemble (e.g. repeated impulse-hammer taps).
    Each is rebuilt into a pydvma ``TimeData`` and the whole list is wrapped
    in a ``TimeDataList`` so ``analysis.calculate_tf_averaged`` can average the
    cross-spectra BEFORE forming the H1 estimator (no per-set sub-frame
    averaging — this is averaging *across* independent measurements). Returns
    tf_data (Nf, N_out) complex and coherence (Nf, N_out), same marshalling as
    ``calc_tf``.
    """
    tdl = datastructure.TimeDataList([
        _time_data(s['time_axis'], s['time_data'], s['n_channels'], s['fs'])
        for s in sets
    ])
    tf = analysis.calculate_tf_averaged(tdl, ch_in=int(ch_in), window=(window or None))
    coh = None if tf.tf_coherence is None else _arr(tf.tf_coherence)
    return {'freq_axis': _arr(tf.freq_axis), 'tf_data': _arr(tf.tf_data), 'coherence': coh}


def calc_best_match(sets, freq_range=None, set_ref=0, ch_ref=0):
    """Relative TF scaling factors (Qt's ``analysis.best_match``).

    Mirrors the Qt logger's Scaling tool (``gui.py:best_match`` →
    ``analysis.best_match``): every set's transfer-function columns are rescaled
    to best match ONE reference column of ONE reference set over the visible
    frequency window, so a family of TFs measured at different drive levels /
    gains can be overlaid. The factor is the RMS-magnitude ratio to the
    reference (with the sign taken from a real least-squares fit), computed on a
    common interpolated grid.

    ``sets`` is a LIST of ``{freq_axis, tf_data, n_tf}`` payloads — one per set's
    measured TF (the same interleaved-complex ``[re, im, ...]`` marshalling the
    fit path uses; ``n_tf`` is the OUTPUT-column count). Each is rebuilt into a
    pydvma ``TfData`` and wrapped in a ``TfDataList`` so ``analysis.best_match``
    interpolates every set/column onto the reference grid over ``freq_range``.

    ``freq_range`` is ``[lo, hi]`` Hz (the app's committed shared frequency
    window); ``None`` (or a malformed range) falls back to the reference set's
    full band. ``set_ref``/``ch_ref`` index the reference set (in ``sets`` order)
    and its reference OUTPUT column.

    Returns ``{'factors': [<per-column array>, ...]}`` — one marshalled real
    array of per-column factors per set, in ``sets`` order (the reference
    column's own factor is 1). The JS side (``actions.calcBestMatch``) stores
    each RESCALED line's factor, times the factor the reference line displays
    with, as that line's transfer-function calibration (its ``TfCal``, saved
    in the ``.dvma`` and shown in the Calibrate dialog's Transfer function
    section), leaves the reference line and every channel calibration as they
    were, and offers an Undo. That is the webui's version of Qt's
    ``set_calibration_factors_all``, which replaced the channel factors.
    """
    tfs = []
    for s in sets:
        fa = np.asarray(_get(s, 'freq_axis'), dtype=np.float64)
        ntf = int(_get(s, 'n_tf'))
        G = _complex_grid(_get(s, 'tf_data'), ntf)
        # settings only carry a nominal channel count; best_match ignores fs.
        tfs.append(datastructure.TfData(fa, G, None, _settings(1.0, ntf + 1)))
    tdl = datastructure.TfDataList(tfs)
    sref = int(set_ref)
    # Pass analysis.best_match a concrete 2-element range. Its own None
    # fallback cannot see a JS-null proxy (JsNull is not `None`, so it must
    # be tested with `not`) or an empty/short range; `not freq_range` catches
    # those and Python None alike, while a real [lo, hi] is truthy.
    if not freq_range or (hasattr(freq_range, '__len__') and len(freq_range) < 2):
        fr = np.asarray(tdl[sref].freq_axis[[0, -1]], dtype=np.float64)
    else:
        fr = np.asarray([float(freq_range[0]), float(freq_range[1])], dtype=np.float64)
    factors = analysis.best_match(tdl, freq_range=fr, set_ref=sref, ch_ref=int(ch_ref))
    return {'factors': [_arr(np.asarray(f, dtype=np.float64)) for f in factors]}


def legacy_to_dvma(npy_bytes):
    """Convert a legacy pickle ``.npy`` (pydvma <=1.4.0) to ``.dvma`` bytes.

    Old pydvma saved a dataset as a length-1 object ndarray pickled into a
    ``.npy`` file (``np.save(..., np.array([DataSet(...)]))``). ``npy_bytes``
    arrives as a JS ``Uint8Array`` (which ``bytes(...)`` faithfully turns into
    a Python ``bytes``); it is loaded with ``allow_pickle=True`` /
    ``fix_imports=True`` (Py2->Py3 pickle compatibility), the single ``DataSet``
    is pulled out (``d[0]``), and ``container.save_bytes`` writes a real
    ``.dvma`` zip straight into memory — no temp file at all — returned as
    ``{'dvma': <bytes>}``.

    The returned Python ``bytes`` marshals across the worker's ``toJs``
    (``create_proxies=False``) boundary as a JS ``Uint8Array`` — exactly what
    the client feeds to ``readDvma``.

    STALE-WHEEL GUARD: old pydvma pickles (<= 1.4.0) predate one or more of
    the per-kind ``*_list`` attributes on ``DataSet`` (e.g. the 2019/4C6-era
    files lack ``modal_data_list``), and ``container.save_bytes`` (via the
    shared ``_write_dataset`` writer) reads every list, so it would raise
    ``AttributeError: 'DataSet' object has no attribute 'modal_data_list'``.
    Repo pydvma fixes this in ``DataSet.__setstate__``, but a browser
    session may still be running an OLD cached engine wheel without that
    fix. We re-apply the same normalisation here so a legacy ``.npy``
    loads even against a stale wheel. Idempotent on a DataSet that
    ``__setstate__`` (new wheel) already normalised.
    """
    d = np.load(io.BytesIO(bytes(npy_bytes)), allow_pickle=True, fix_imports=True)
    ds = _normalise_legacy_dataset(d[0])
    return {'dvma': container.save_bytes(ds)}


def _normalise_legacy_dataset(ds):
    """Ensure a legacy-unpickled ``DataSet`` carries every ``*_list``.

    Fills in any per-kind list attribute a pre-1.4.0 pickle predates with an
    empty instance of the right type, so ``container.save``/``save_bytes``
    never trips over a missing list. Mirrors ``DataSet.__setstate__`` in
    repo pydvma; kept here as well so stale engine wheels (shipped before
    that fix) still import legacy files. Returns ``ds`` (mutated in place).
    """
    list_classes = {
        'time_data_list': datastructure.TimeDataList,
        'freq_data_list': datastructure.FreqDataList,
        'cross_spec_data_list': datastructure.CrossSpecDataList,
        'tf_data_list': datastructure.TfDataList,
        'modal_data_list': datastructure.ModalDataList,
        'sono_data_list': datastructure.SonoDataList,
        'meta_data_list': datastructure.MetaDataList,
    }
    for name, cls in list_classes.items():
        if not hasattr(ds, name):
            setattr(ds, name, cls())
    return ds


def file_to_dvma(data, name):
    """Load any file Load Data accepts (other than a ``.dvma``) and return
    ``.dvma`` bytes.

    The browser's Load Data sends a ``.mat`` or ``.csv`` here (``data`` a JS
    ``Uint8Array``): pydvma's own CSV and MATLAB exports, a JW-logger
    ``.mat``, or the Vibration Apps' transfer-function CSV. The bytes are
    written, under their own file name, into a fresh
    ``tempfile.TemporaryDirectory`` (in-memory under pyodide, a real per-call
    temp dir on the native host, removed again afterwards) and read with
    ``pydvma.file.load_data`` itself, so the web app accepts exactly what
    Python does and refuses the rest with the same messages. Only the base of
    ``name`` is used: it is a file name from the browser, never a path. The
    dataset is serialised with ``container.save_bytes`` and returned as
    ``{'dvma': <bytes>}`` for ``readDvma``.

    Raises:
        ValueError: The file is not one ``load_data`` reads (its message
            names the file).
    """
    from pydvma import file as pfile
    base = os.path.basename(str(name).replace('\\', '/'))
    if base in ('', '.', '..'):
        raise ValueError('%r is not a file pydvma can load: Load Data reads '
                         '.dvma, legacy .npy, .mat and .csv files.' % str(name))
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, base)
        with open(path, 'wb') as f:
            f.write(bytes(data))
        ds = pfile.load_data(path)
    if ds is None:
        raise ValueError('%s is not a file pydvma can load: Load Data reads '
                         '.dvma, legacy .npy, .mat and .csv files.' % base)
    return {'dvma': container.save_bytes(ds)}


def dvma_to_csv(dvma_bytes):
    """The web app's Export CSV: the document Save builds (``.dvma`` bytes)
    as the text of ``pydvma.file.export_to_csv``'s file, UTF-8, returned as
    ``{'csv': <bytes>}``. One writer for Python and the app.

    Raises:
        ValueError: The document holds no data.
    """
    from pydvma import file as pfile
    ds = pfile._as_dataset(container.load_bytes(bytes(dvma_bytes)), 'Export CSV')
    return {'csv': _exchange.dataset_to_csv_text(ds).encode('utf-8')}


def dvma_to_mat(dvma_bytes):
    """The web app's Export Matlab: the document Save builds (``.dvma``
    bytes) as the file ``pydvma.file.export_to_matlab`` writes, returned as
    ``{'mat': <bytes>}``. One writer for Python and the app.

    Raises:
        ValueError: The document holds no data.
    """
    from pydvma import file as pfile
    ds = pfile._as_dataset(container.load_bytes(bytes(dvma_bytes)), 'Export Matlab')
    buf = io.BytesIO()
    scipy.io.savemat(buf, _exchange.dataset_to_mat_dict(ds), oned_as='column',
                     do_compression=True)
    return {'mat': buf.getvalue()}


def clean_impulse(time_axis, time_data, n_channels, fs, ch_impulse):
    """Zero the noise floor around an impulse on channel ``ch_impulse``.

    Rebuilds a ``TimeData`` from the flat JS arrays, runs
    ``analysis.clean_impulse`` (estimates the pulse width, keeps the data up to
    the peak, then half-cosine-ramps the tail to zero), and returns the cleaned
    capture as ``{time_axis, time_data}`` — ``time_data`` flattened row-major
    so the JS side can replace the source set's TimeData in place.
    """
    td = _time_data(time_axis, time_data, n_channels, fs)
    cleaned = analysis.clean_impulse(td, ch_impulse=int(ch_impulse))
    return {'time_axis': _arr(cleaned.time_axis), 'time_data': _arr(cleaned.time_data)}


def reference_tone_calibration(time_axis, time_data, n_channels, fs, channel, ref_rms,
                               freq, vmax=None):
    """Sensitivity of ``channel`` from an acoustic calibrator's reference tone.

    Rebuilds a ``TimeData`` and runs `pydvma.acoustics.reference_tone_calibration`
    (middle 80 % of the record). ``vmax`` is the channel's input rail in stored
    units for the clip check; ``None`` (or a non-numeric value) skips the check,
    since the rebuilt settings would otherwise judge a volts capture against a
    default 1.0 rail nobody stated. Returns the result dict with plain Python
    floats, bools and a list of warning strings; a ``ref_rms`` that is not a
    finite number above zero raises ``ValueError``, so no non-finite number
    is ever answered.
    """
    from pydvma import acoustics
    td = _time_data(time_axis, time_data, n_channels, fs)
    rail = _opt_float(vmax)
    if rail is not None:
        td.settings.VmaxSC = rail
        td.settings.device_driver = 'mock'
    out = acoustics.reference_tone_calibration(td, int(channel), float(ref_rms), float(freq),
                                               check_clip=rail is not None)
    return {k: ([str(w) for w in v] if k == 'warnings' else
                bool(v) if k == 'clipped' else float(v)) for k, v in out.items()}


def resample_time(time_data, n_channels, fs, fs_new):
    """Band-limited resample of a raw capture to a new sample rate.

    One op, two callers (round-9): the browser (Web Audio) side of the
    logging digital low-pass — the page records at the context's native
    rate and, with the Setup low-pass on, hands the raw capture here to
    come down to the requested fs — and the Time view's Resample tool
    (including "resample to match"). ``analysis.resample_to_fs`` does the
    work: rational polyphase FIR, ~96 dB anti-alias stopband at the new
    Nyquist when downsampling (the noise-reducing direction), stopband at
    the ORIGINAL Nyquist when upsampling (band-limited interpolation — no
    invented high-frequency content), zero-phase either way. Returns
    ``{time_data, fs_out, up, down}`` — ``time_data`` flattened row-major;
    the JS side rebuilds the time axis from ``fs_out``.
    """
    y = np.asarray(time_data, dtype=np.float64).reshape(-1, int(n_channels))
    y_out, fs_out, (up, down) = analysis.resample_to_fs(y, float(fs), float(fs_new))
    return {'time_data': _arr(y_out), 'fs_out': float(fs_out), 'up': int(up), 'down': int(down)}


# --------------------------------------------------------------------------- #
# Modal fitting (Wave-A Task A1)
# --------------------------------------------------------------------------- #

def _complex_grid(flat, n_cols):
    """De-interleave a flat complex buffer into a ``(rows, n_cols)`` array.

    JS marshals a complex array as ``[re, im, re, im, ...]`` (row-major); this
    reverses that into a numpy complex matrix. ``n_cols`` is the column count
    (TF output channels), so ``rows`` follows from the buffer length.
    """
    g = np.asarray(flat, dtype=np.float64).ravel()
    z = g[0::2] + 1j * g[1::2]
    return z.reshape(-1, int(n_cols))


def _tf_from_flat(freq_axis, tf_data, n_tf, fs, n_channels):
    """Rebuild a pydvma ``TfData`` from the marshalled measured TF columns.

    ``tf_data`` is the interleaved-complex buffer of shape ``(Nf, n_tf)`` (the
    OUTPUT columns ``calculate_tf`` produced), ``n_tf`` the output-column count.
    A minimal ``MySettings`` carries ``fs`` / source ``n_channels`` for the
    reconstruction helpers (which override ``settings.channels`` themselves).
    ``channel_cal_factors`` defaults to ones — the browser applies calibration
    at display time (model.ts seam), so the engine fits RAW columns and the
    overlay stays consistent with the plotted (uncalibrated) TF.
    """
    f = np.asarray(freq_axis, dtype=np.float64)
    G = _complex_grid(tf_data, n_tf)
    return datastructure.TfData(f, G, None, _settings(fs, n_channels))


def _rebuild_modal(M, settings, test_name=None):
    """Reconstruct a ``ModalData`` from a marshalled ``M`` matrix (or ``None``).

    ``M`` is the ``{shape, data, complex}`` dict the JS modal store round-trips
    (stateless engine — the store holds ``M`` and re-sends it). Each row is a
    packed mode ``[fn, zn, an*N, pn*N, rk*N, rm*N]``; they are replayed through
    ``add_mode`` so the summary arrays (fn/zn/an/pn) and channel count refresh.
    Returns ``None`` when there is no prior matrix (a fresh model).
    """
    if not M:                            # None / JsNull / empty
        return None
    shape = list(_get(M, 'shape') or [])
    data = np.asarray(_get(M, 'data'), dtype=np.float64).ravel()
    if data.size == 0 or len(shape) != 2 or shape[0] == 0:
        return None
    rows = data.reshape(int(shape[0]), int(shape[1]))
    md = datastructure.ModalData(settings=settings, test_name=test_name)
    for row in rows:
        md.add_mode(row)
    return md


def _get(d, k):
    """Read key ``k`` from a payload that may arrive as a dict, a Map-like
    JsProxy, or a plain-object JsProxy.

    Top-level kwargs are converted by ``callKwargs``, but payload values
    NESTED inside lists/objects cross the FFI as ``JsProxy``. A Map-like
    proxy exposes ``.get``; a plain-object proxy exposes its properties as
    Python attributes — but does NOT support ``in`` (raises "argument of
    type 'pyodide.ffi.JsProxy' is not iterable", the export_mat bug), so
    the membership test must not be used here. Missing keys → None.
    """
    if isinstance(d, dict):
        return d.get(k)
    get = getattr(d, 'get', None)
    if callable(get):
        return get(k)
    return getattr(d, k, None)


def _fit_subranges(f, mag, freq_range, n_modes):
    """Split ``freq_range`` into up to ``n_modes`` single-peak sub-windows.

    pydvma's ``modal_fit_all_channels`` fits ONE mode per call, so multi-mode
    ("Fit 2 / Fit 3") is realised by detecting the strongest peaks in the
    visible window (peakutils, shipped in the engine) and fitting each in its
    own sub-range, split at the midpoints between adjacent peaks. Degrades
    gracefully: ``n_modes == 1``, too few points, a flat window, or a missing
    peakutils all fall back to a single fit over the whole ``freq_range``; if
    fewer than ``n_modes`` peaks are found only those are fitted.
    """
    lo, hi = float(freq_range[0]), float(freq_range[1])
    if n_modes <= 1 or _pu is None:
        return [[lo, hi]]
    sel = np.where((f > lo) & (f < hi))[0]
    if sel.size < 3:
        return [[lo, hi]]
    fw = f[sel]
    mw = np.asarray(mag, dtype=np.float64)[sel]
    mmax = np.max(mw)
    if not np.isfinite(mmax) or mmax <= 0:
        return [[lo, hi]]
    min_dist = max(1, int(mw.size * 0.02))
    try:
        idx = _pu.indexes(mw / mmax, thres=0.1, min_dist=min_dist)
    except Exception:
        idx = np.array([], dtype=int)
    idx = np.asarray(idx, dtype=int)
    if idx.size == 0:
        return [[lo, hi]]
    # Keep the n_modes strongest peaks, then order them by frequency.
    order = np.argsort(mw[idx])[::-1][:int(n_modes)]
    chosen = np.sort(fw[idx[order]])
    edges = [lo]
    for i in range(len(chosen) - 1):
        edges.append(0.5 * (chosen[i] + chosen[i + 1]))
    edges.append(hi)
    return [[edges[i], edges[i + 1]] for i in range(len(chosen))]


def _delete_modes(md, indices):
    """Delete rows ``indices`` from ``md``, returning the shrunk ModalData —
    or ``None`` when every mode is removed.

    Works around a pydvma bug (present in the shipped 1.5.0 wheel and repo
    ``datastructure.py``): ``ModalData.delete_mode`` unconditionally calls
    ``modal.unpack_matrix(self.M)`` on the POST-delete matrix, and
    ``unpack_matrix`` indexes ``X[0, :]`` — so deleting the LAST remaining
    mode leaves a ``(0, 6)`` matrix and raises ``IndexError: index 0 is out
    of bounds for axis 0 with size 0`` (the round-4 "Fit → Reject" crash,
    triggered from ``calc_fit`` below, and the same latent crash when a
    re-fit replaces every existing mode in its window). We detect the "no
    survivors" case up front and return an empty model (``None``) instead of
    invoking the crashing path; when at least one mode survives,
    ``delete_mode`` is safe
    and is used directly. Stateless: the caller re-marshals whatever we
    return, so ``None`` cleanly clears the JS store's mode chip.
    """
    rows = np.atleast_2d(md.M)
    keep = np.ones(rows.shape[0], dtype=bool)
    keep[np.asarray(indices, dtype=int)] = False
    if not keep.any():
        return None
    md.delete_mode(np.asarray(indices, dtype=int))
    return md


def _modal_summary(md):
    """Marshal a ModalData's matrix + per-mode summary arrays for the JS store.

    Returns ``M`` (the full parameter matrix the store re-sends) plus the
    fn/zn/an/pn summaries that drive the floating mode chip. An empty / ``None``
    model returns zero-length arrays so the store can clear its table.
    """
    if md is None or len(np.atleast_2d(md.M)) == 0 or np.size(md.M) == 0:
        empty = np.zeros(0)
        return {'M': _arr(np.zeros((0, 0))), 'fn': _arr(empty), 'zn': _arr(empty),
                'an': _arr(np.zeros((0, 0))), 'pn': _arr(np.zeros((0, 0)))}
    return {'M': _arr(md.M), 'fn': _arr(md.fn), 'zn': _arr(md.zn),
            'an': _arr(np.atleast_2d(md.an)), 'pn': _arr(np.atleast_2d(md.pn))}


def _global_recon_slice(md, f, measurement_type, mute, off, ncols, tf_list=None):
    """GLOBAL reconstruction of ``md``, EXCLUDING muted modes, sliced to
    columns ``[off : off+ncols]``, over ``f``. With ``tf_list`` the
    constants and the global residues are re-solved against the measured
    TFs, and the residues fade out beyond the band they were solved on
    (``fade_residues``): extrapolated they run away (lab feedback 2026-10,
    a single-mode fit's line climbing off both ends of the axis). Without
    it the modes are summed with no residues.

    ``mute`` is the list of mode-row indices the user has muted in the chip
    (round-4 item 9 — a muted mode stays in ``M`` and in the summary, but is
    dropped from the whole-model overlay). Muting is realised statelessly: the
    JS store keeps the full ``M`` and re-sends the mute list, and here we
    reconstruct from a filtered copy so nothing in the stored model changes.

    ``off``/``ncols`` pick this SET's block of the joint reconstruction: a
    shared-pole model spanning several sets (item 7) fits one ``M`` whose
    ``an``/``pn``/… columns concatenate every set's TF columns in list order,
    so ``reconstruct_transfer_function_global`` yields ``(Nf, total_cols)`` and
    each set's lines are the contiguous block starting at its cumulative column
    offset. For the single-set case ``off == 0`` and ``ncols`` is the set's TF
    column count (identical to the pre-item-7 behaviour). ``tf_list`` holds
    every set on its own axis; the re-estimated constants of each set's
    columns come from that set's own points, so ``f`` (this set's axis) need
    not match any other set's. Returns
    ``(freq_axis_arr, tf_data_arr)`` marshalled — empty when the filtered model
    has no surviving modes.
    """
    empty = (_arr(np.zeros(0)), _arr(np.zeros((0, int(ncols)), dtype=complex)))
    if md is None or np.size(md.M) == 0:
        return empty
    rows = np.atleast_2d(md.M)
    mute_idx = set(int(i) for i in (mute or []))
    keep = [i for i in range(rows.shape[0]) if i not in mute_idx]
    if not keep:
        return empty
    md_vis = datastructure.ModalData(settings=md.settings, test_name=md.test_name)
    for i in keep:
        md_vis.add_mode(rows[i])
    if tf_list is not None:
        # Round-7g: with the measured TFs available, the global overlay uses
        # the RE-ESTIMATED model (constants + per-channel global residues
        # re-solved linearly at the stored poles) rather than the raw sum of
        # locally-fitted rows. try/except covers a cached pre-7g wheel whose
        # reconstruct_transfer_function_global lacks the kwarg.
        try:
            rg = modal.reconstruct_transfer_function_global(
                md_vis, f, measurement_type,
                tf_data_list=datastructure.TfDataList(list(tf_list)),
                fade_residues=True)
        except TypeError:
            rg = modal.reconstruct_transfer_function_global(md_vis, f, measurement_type)
    else:
        rg = modal.reconstruct_transfer_function_global(md_vis, f, measurement_type)
    return _arr(rg.freq_axis), _arr(rg.tf_data[:, int(off):int(off) + int(ncols)])


def _build_fit_specs(freq_axis, tf_data, n_tf, ch_in, n_channels, fs, sets):
    """Normalise the single-set top-level args OR a multi-set ``sets`` list into
    a uniform list of per-set fit specs.

    Each returned spec is ``{'tf': TfData, 'n_cols': int}`` — the rebuilt
    ``TfData`` (on the set's OWN frequency axis) and its TF column count. When
    ``sets`` is provided (item 7, shared-pole joint fitting) every element is a
    ``{freq_axis, tf_data, n_tf, ch_in, n_channels, fs}`` payload (``ch_in`` is
    bookkeeping only — the TF is already computed, and ``modal_fit_all_channels``
    consumes the columns directly regardless of which channel was the input);
    an orphan set simply passes ``ch_in=None``. When ``sets`` is falsy the single
    top-level payload is wrapped into a length-1 list, so the downstream fit /
    reconstruction path is identical for one set or many.

    ``ch_in`` is accepted purely so the JS side may send it uniformly; it does
    not affect the fit or the reconstruction geometry here (the browser tracks
    the out/in remap on its side — see ``tfChannels.ts``).
    """
    if sets:
        raw = list(sets)
    else:
        raw = [{'freq_axis': freq_axis, 'tf_data': tf_data, 'n_tf': n_tf,
                'ch_in': ch_in, 'n_channels': n_channels, 'fs': fs}]
    specs = []
    for s in raw:
        fa = _get(s, 'freq_axis')
        td = _get(s, 'tf_data')
        ntf = int(_get(s, 'n_tf'))
        nch = _get(s, 'n_channels')
        nch = int(nch) if nch is not None else ntf + 1
        s_fs = _get(s, 'fs')
        s_fs = float(s_fs) if s_fs is not None else (float(fs) if fs is not None else 1.0)
        tf = _tf_from_flat(fa, td, ntf, s_fs, nch)
        specs.append({'tf': tf, 'n_cols': ntf})
    return specs


def calc_fit(freq_axis=None, tf_data=None, n_tf=None, ch_in=None, n_channels=None,
             fs=None, sets=None, M=None, freq_range=None, measurement_type='acc',
             action='fit', n_modes=1, index=None, mute=None):
    """Modal fit / reject / delete-one / refine / reconstruction over one OR
    several sets' TFs (with SHARED poles across sets — item 7).

    STATELESS (spec §11): the JS modal store owns the accumulated modal matrix
    ``M`` and re-sends it every call; this op never keeps state between calls.
    Mirrors the Qt driver (``gui.py:fit_mode`` / ``reject_mode`` /
    ``view_modal_reconstruction``), whose ``fit_mode`` passes the WHOLE
    ``tf_data_list`` so one ``fn``/``zn`` per mode is fitted jointly across
    every set's columns with per-column amplitudes (the hammer-test workflow).

    TARGET SHAPE:
    - Single set (backward compatible): the top-level ``freq_axis / tf_data /
      n_tf / ch_in / n_channels / fs`` describe one TF. ``ch_in`` is BOOKKEEPING
      only (the TF is already computed; the fit and reconstruction never re-drop
      an input channel) and now defaults to ``None`` so an ORPHAN TF — whose
      columns ARE the lines and which the JS side sends with no ``ch_in`` (round-5
      item 3 / round-6 bug 1) — fits without the previous
      ``TypeError: missing 'ch_in'``.
    - Multiple sets (``sets`` is a LIST of ``{freq_axis, tf_data, n_tf, ch_in,
      n_channels, fs}`` payloads): the sets are jointly fitted with SHARED poles;
      the reconstruction columns concatenate every set's columns in list order
      and are returned SLICED per set (see ``slices``). The sets may be on
      different frequency axes (other fs or Δf, a stepped sine): each is fitted
      on its OWN points inside the window, every column weighted equally
      whatever its resolution (``modal_fit_all_channels``), and nothing is
      interpolated. A set with no point inside the fit window raises the
      fitter's ``ValueError`` naming it (the store shows it as a toast).
      ``freq_range`` defaults to the span of every set's axis.

    ACTIONS (identical for one or many sets):
    - ``'fit'``  — fit ``n_modes`` mode(s) over ``freq_range``
      (``modal_fit_all_channels``; Fit 2/3 via ``_fit_subranges`` on set 0's
      magnitude — a shared peak appears in every set), delete any existing modes
      whose ``fn`` falls in that window (re-fitting a peak REPLACES it), then
      ``add_mode`` the new one(s).
    - ``'reject'`` — delete modes with ``fn`` in ``freq_range``.
    - ``'delete_one'`` — delete the single mode at row ``index`` (chip × button).
    - ``'refine'`` — simultaneously refine EVERY mode from the current ``M``
      (``modal.modal_refine`` over the joint list; seeded from ``M``). Adds
      ``{converged, cost_before, cost_after}`` so the store auto-reverts a
      non-improving refine (round-4 item 10).
    - ``'recon'`` — no fit; just recompute the overlays from ``M`` (mute change).

    RETURN: ``{M, fn, zn, an, pn, message}`` (the SHARED model — one ``M``, one
    ``fn``/``zn`` per mode) plus, for backward compatibility, the FIRST set's
    ``recon_freq_axis / recon_tf_data`` (local, pink) and ``global_freq_axis /
    global_tf_data`` (grey dashed) exactly as before, AND a ``slices`` list —
    one entry PER target set, in column order, each
    ``{recon_freq_axis, recon_tf_data, global_freq_axis, global_tf_data,
    n_cols}`` (its own block of the joint reconstruction). The JS side maps each
    slice back to its set's lines. ``refine`` also carries
    ``converged``/``cost_before``/``cost_after``. All arrays via ``_arr``; recon
    TFs are complex ``(Nf, n_cols)`` matching that set's measured columns 1:1
    (empty for a reject / a model that ends empty); a set's global overlay is
    on that set's own axis.
    """
    specs = _build_fit_specs(freq_axis, tf_data, n_tf, ch_in, n_channels, fs, sets)
    # Every set keeps its OWN frequency axis: the fitters read each set on
    # its own points (shared poles, columns weighted equally), so nothing is
    # interpolated onto set 0's axis.
    tf_list = [sp['tf'] for sp in specs]
    fit_settings = tf_list[0].settings
    fit_test_name = tf_list[0].test_name
    f = tf_list[0].freq_axis
    # `not freq_range` catches None, a JS-null proxy, and an empty range; a
    # real [lo, hi] (Python list or JS array proxy) is truthy. The default
    # spans every set's axis, as modal_fit_all_channels' own default does.
    if not freq_range:
        freq_range = [min(float(t.freq_axis[0]) for t in tf_list),
                      max(float(t.freq_axis[-1]) for t in tf_list)]
    else:
        freq_range = [float(freq_range[0]), float(freq_range[1])]

    # Cumulative column offsets: set i owns recon columns [off_i : off_i+n_cols].
    offsets = []
    off = 0
    for sp in specs:
        offsets.append(off)
        off += int(sp['n_cols'])

    md = _rebuild_modal(M, fit_settings, fit_test_name)
    new_modes = []
    message = ''
    refine_info = None

    if action == 'fit':
        mag = (np.abs(tf_list[0].tf_data[:, 0])
               if tf_list[0].tf_data.shape[1] > 0 else np.abs(f) * 0)
        for lo, hi in _fit_subranges(f, mag, freq_range, int(n_modes)):
            m = modal.modal_fit_all_channels(
                datastructure.TfDataList(list(tf_list)), freq_range=[lo, hi],
                measurement_type=measurement_type)
            new_modes.append(np.asarray(m.M[0, :], dtype=np.float64))
        message = modal.MESSAGE
        # Replace any existing modes in the fitted window, then add the new ones.
        if md is not None and np.size(md.M) > 0:
            fn_all = np.atleast_2d(md.M)[:, 0]
            in_range = np.where((fn_all > freq_range[0]) & (fn_all < freq_range[1]))[0]
            if in_range.size > 0:
                md = _delete_modes(md, in_range)   # None if the window covered them all
        for row in new_modes:
            if md is None or np.size(md.M) == 0:
                md = datastructure.ModalData(row, settings=fit_settings, test_name=fit_test_name)
            else:
                md.add_mode(row)

    elif action == 'reject':
        if md is not None and np.size(md.M) > 0:
            fn_all = np.atleast_2d(md.M)[:, 0]
            in_range = np.where((fn_all > freq_range[0]) & (fn_all < freq_range[1]))[0]
            if in_range.size > 0:
                md = _delete_modes(md, in_range)   # None when the last mode(s) go
                message = 'Mode fits deleted.'

    elif action == 'delete_one':
        if md is not None and np.size(md.M) > 0 and index is not None:
            n_rows = np.atleast_2d(md.M).shape[0]
            idx = int(index)
            if 0 <= idx < n_rows:
                md = _delete_modes(md, [idx])      # None when it was the last mode
                message = 'Mode deleted.'

    elif action == 'refine':
        # Ignore any visible window: refine the WHOLE model over the modes' band
        # (modal_refine's own default). Seeded from the current M, joint over
        # every set's columns (shared poles).
        if md is not None and np.atleast_2d(md.M).shape[0] >= 1:
            md_refined, refine_info = modal.modal_refine(
                md, datastructure.TfDataList(list(tf_list)),
                freq_range=None, measurement_type=measurement_type)
            md = md_refined
            message = ('Refined {} mode(s).'.format(np.atleast_2d(md.M).shape[0])
                       if refine_info['converged'] else 'Refinement did not improve the fit.')

    # action == 'recon' (or any other) just re-marshals md + overlays below.

    out = _modal_summary(md)
    out['message'] = message
    if refine_info is not None:
        out['converged'] = bool(refine_info['converged'])
        out['cost_before'] = float(refine_info['cost_before'])
        out['cost_after'] = float(refine_info['cost_after'])

    # Local reconstruction (pink) — only the just-fitted modes, dense over the
    # fit window, one (Nf, total_cols) image sliced per set. Empty for reject /
    # recon (no fresh fit to highlight).
    rc_full = None
    f_local = None
    if new_modes:
        m_local = datastructure.ModalData(settings=fit_settings, test_name=fit_test_name)
        for row in new_modes:
            m_local.add_mode(row)
        f_local = np.linspace(freq_range[0], freq_range[1], 500)
        rc_full = modal.reconstruct_transfer_function(m_local, f_local, measurement_type)

    # Per-set slices: local (shared dense window axis) + global (each set's own
    # measured axis), each sliced to that set's column block.
    slices = []
    for sp, off_i in zip(specs, offsets):
        ncols = int(sp['n_cols'])
        if rc_full is not None:
            loc_axis = _arr(f_local)
            loc_data = _arr(rc_full.tf_data[:, off_i:off_i + ncols])
        else:
            loc_axis = _arr(np.zeros(0))
            loc_data = _arr(np.zeros((0, ncols), dtype=complex))
        g_axis, g_data = _global_recon_slice(
            md, sp['tf'].freq_axis, measurement_type, mute, off_i, ncols,
            tf_list=tf_list)
        slices.append({'recon_freq_axis': loc_axis, 'recon_tf_data': loc_data,
                       'global_freq_axis': g_axis, 'global_tf_data': g_data,
                       'n_cols': ncols})
    out['slices'] = slices

    # Backward-compatible top-level = FIRST set's overlays (single-set callers
    # and the existing tests read these; the store reads `slices`).
    first = slices[0]
    out['recon_freq_axis'] = first['recon_freq_axis']
    out['recon_tf_data'] = first['recon_tf_data']
    out['global_freq_axis'] = first['global_freq_axis']
    out['global_tf_data'] = first['global_tf_data']

    return out


def calc_damping(time_axis, time_data, n_channels, fs, ch, nperseg, start_time=None,
                 method='stft', voices_per_octave=16, w0=6.0, peak_threshold=None,
                 f_min=None, f_max=None):
    """Modal damping from a time-frequency image's per-band free decay (Sono card).

    ``method='stft'`` (default) wraps ``analysis.calculate_damping_from_sono``:
    the log-decrement fit on channel ``ch``'s STFT bands (``nperseg`` window).
    ``method='cwt'`` wraps ``analysis.calculate_damping_from_cwt``: the same fit
    on a complex Morlet CWT image (``voices_per_octave`` / ``w0``), whose
    constant-Q resolution separates closely-spaced low-frequency modes an STFT
    window smears together; ``nperseg`` is ignored for CWT.

    ``f_min`` / ``f_max`` (Hz, CWT ONLY — the STFT fit has no band control)
    restrict the FITTED band exactly as they restrict the sonogram, and they
    are what makes the CWT fit possible on a lab-length record: the wavelet
    image is ``n_freqs x n_columns`` complex, so 30 s at 48 kHz over the whole
    default band asks for ~3.7 GB, and pydvma refuses anything past the
    engine's ceiling (`analysis.CWT_MAX_IMAGE_BYTES`) with a sizing error.
    Narrowing the band drops rows AND lets the fit decimate its time axis. The
    card's two boxes are independent (``_f_range``).

    ``start_time`` (seconds) picks the free-decay start; ``None`` lets pydvma
    infer it (pretrigger-based, with a fallback). ``peak_threshold`` is the
    normalised 0..1 peak-picking threshold; ``None`` keeps pydvma's automatic
    choice. Both are the knobs of the round-7 interactive damping UI.

    Returns per-detected-mode ``fn`` (Hz) and ``Qn = 1/(2 zeta)`` PLUS the full
    peak-picking / fit context the interactive panel draws (the round-7
    rebuild — this used to be discarded): ``start_time`` / ``threshold``
    actually used, the start-slice spectrum (``slice_freq`` / ``slice_mag``),
    the candidate peaks (``peaks_freq`` / ``peaks_mag``), and per-fitted-mode
    decay arrays (``fits[i].t_fit / real_fit / real_data / f_peak / Qn`` — the
    "Real Part of Log(S) vs fitted curve" lines the Qt DampingFitWindow drew),
    plus each fit's noise floor ``noise`` (ln|S|), ``t_cross`` (s, where the
    decay meets it) and ``range_db``: only the decay above the floor is fitted
    (see `analysis._fit_modes_from_image`).

    Stale-wheel guard: ``method='cwt'`` against a wheel without
    ``calculate_damping_from_cwt`` raises a clear "engine wheel too old"
    message instead of an opaque ``AttributeError``, and a wheel that predates
    a keyword we pass reports the same. That guard is matched on the
    "unexpected keyword argument" text ONLY — a genuine ``TypeError`` from
    inside the fit must propagate as itself, not be relabelled as a stale
    wheel (which sent the user to reload the app for a bug in the maths).
    """
    td = _time_data(time_axis, time_data, n_channels, fs)
    # `not start_time` handles None / a JS-null proxy (an explicit 0.0 start
    # also defers to inference — harmless, the free-decay start is never 0).
    st = float(start_time) if start_time else None
    # 0.0 is a legal explicit threshold, so test against None-ish only. A JS
    # null arrives as a falsy proxy; a real number survives float().
    try:
        thr = float(peak_threshold) if peak_threshold is not None else None
    except (TypeError, ValueError):
        thr = None
    # Only pass the new kwarg when actually set, so a cached pre-round-7 wheel
    # (no `peak_threshold` in its signature) still serves the default flow; an
    # EXPLICIT threshold against such a wheel gets the clear stale-wheel error.
    kw = {} if thr is None else {'peak_threshold': thr}
    stale = ('Damping needs a newer engine: the loaded pydvma wheel predates '
             'the interactive damping controls. Reload once builds settle.')

    def _stale_only(e):
        """Re-raise as the stale-wheel note ONLY for a signature mismatch."""
        if 'unexpected keyword argument' in str(e):
            raise ValueError(stale) from e
        raise

    if str(method) == 'cwt':
        if not hasattr(analysis, 'calculate_damping_from_cwt'):
            raise ValueError(
                'CWT damping needs a newer engine: the loaded pydvma wheel has no '
                'calculate_damping_from_cwt. Reload once builds settle, or use the '
                'STFT method.'
            )
        fr = _f_range(f_min, f_max)
        if fr is not None:
            kw['f_range'] = fr
        # Mid-compute progress frames (the wavelet transform is the slow half;
        # see `set_progress_hook`). Probed, not assumed — a cached older wheel
        # has no `progress_callback` parameter and must still run.
        kw.update(_progress_kw(analysis.calculate_damping_from_cwt))
        try:
            fn, Qn, fit = analysis.calculate_damping_from_cwt(
                td, n_chan=int(ch), start_time=st,
                voices_per_octave=int(voices_per_octave), w0=float(w0), **kw)
        except TypeError as e:
            _stale_only(e)
    else:
        try:
            fn, Qn, fit = analysis.calculate_damping_from_sono(
                td, n_chan=int(ch), nperseg=int(nperseg), start_time=st, **kw)
        except TypeError as e:
            _stale_only(e)
    out = {
        'fn': _arr(np.asarray(fn)), 'Qn': _arr(np.asarray(Qn)),
        # Per-fitted-mode decay lines: present on EVERY wheel vintage (the Qt
        # DampingFitWindow always consumed these).
        'fits': [
            {
                't_fit': _arr(np.asarray(m['t_fit'], dtype=np.float64)),
                'real_fit': _arr(np.asarray(m['real_fit'], dtype=np.float64)),
                'real_data': _arr(np.asarray(m['real_data'], dtype=np.float64)),
                'f_peak': float(m['f_peak']),
                'Qn': float(m['Qn']),
                # 2026-11-24 wheels: the bin's floor and where the decay meets it.
                **{k: float(m[k]) for k in ('noise', 't_cross', 'range_db') if k in m},
            }
            for m in fit['fits']
        ],
    }
    if 'threshold' in fit:
        # Round-7+ wheels: the peak-picking context for the interactive panel.
        out.update({
            'start_time': float(fit['start_time']),
            'threshold': float(fit['threshold']),
            'slice_freq': _arr(np.asarray(fit['slice_freq'], dtype=np.float64)),
            'slice_mag': _arr(np.asarray(fit['slice_mag'], dtype=np.float64)),
            'peaks_freq': _arr(np.asarray(fit['peaks_freq'], dtype=np.float64)),
            'peaks_mag': _arr(np.asarray(fit['peaks_mag'], dtype=np.float64)),
        })
    return out


def calc_damping_bands(time_axis, time_data, n_channels, fs, ch, bands='octave',
                       start_time=None, f_min=None, f_max=None):
    """Band-centred decay metrics via the Schroeder integral (Sono card,
    round-7 'by band' damping mode).

    Wraps ``analysis.calculate_damping_by_band``: zero-phase band-pass filter
    bank (``bands``: 'all' | 'octave' | 'third-octave' | 'tenth-decade'),
    per-band Schroeder EDC, straight-line fits -> EDT / T20 / T30 / T60 and
    the equivalent band-centred ``Qn``. NaN metrics mean that band's EDC
    lacked the fit window's decay range — the UI shows those as gaps, not
    errors.

    ``start_time`` (s) picks the decay start (None infers from pretrigger);
    ``f_min`` / ``f_max`` bound the ladder (None -> pydvma's ``4/T .. 0.4*fs``
    default). Returns the ladder arrays plus per-band EDC + T60-fit-line
    plotting payloads (decimated in pydvma to keep the transfer small), and
    each band's ``noise_db`` / ``range_db`` / ``cut_time`` and the
    ``EDT_flag`` / ``T20_flag`` / ``T30_flag`` lists of reasons a metric is
    not trusted (``''`` when it is): the curve stops where the decay meets
    the noise (see `analysis.calculate_damping_by_band`).

    Stale-wheel guard: raises a clear "needs a newer engine" error when the
    loaded wheel predates ``calculate_damping_by_band``.
    """
    if not hasattr(analysis, 'calculate_damping_by_band'):
        raise ValueError(
            'Band damping needs a newer engine: the loaded pydvma wheel has no '
            'calculate_damping_by_band. Reload once builds settle, or use the '
            'peaks method.'
        )
    td = _time_data(time_axis, time_data, n_channels, fs)
    st = float(start_time) if start_time else None
    fr = None
    if f_min and f_max:
        fr = (float(f_min), float(f_max))
    out = analysis.calculate_damping_by_band(
        td, n_chan=int(ch), bands=str(bands), start_time=st, f_range=fr)
    res = {
        'bands': out['bands'],
        'start_time': float(out['start_time']),
        'fc': _arr(out['fc']),
        'f_lo': _arr(out['f_lo']), 'f_hi': _arr(out['f_hi']),
        'EDT': _arr(out['EDT']), 'T20': _arr(out['T20']),
        'T30': _arr(out['T30']), 'T60': _arr(out['T60']),
        'Qn': _arr(out['Qn']),
        'band_data': [],
    }
    if 'cut_time' in out:
        # 2026-11-24 wheels: each band's floor, range above it, cut, and the
        # reasons a metric is not trusted ('' when it is).
        res.update({
            'noise_db': _arr(out['noise_db']), 'range_db': _arr(out['range_db']),
            'cut_time': _arr(out['cut_time']),
            'EDT_flag': list(out['EDT_flag']), 'T20_flag': list(out['T20_flag']),
            'T30_flag': list(out['T30_flag']),
        })
    for b in out['band_data']:
        item = {
            'fc': b['fc'], 'f_lo': b['f_lo'], 'f_hi': b['f_hi'],
            'edc_t': _arr(b['edc_t']), 'edc_db': _arr(b['edc_db']),
        }
        if 'cut_t' in b:
            item['cut_t'] = float(b['cut_t'])
        if 'fit_t' in b:
            item['fit_t'] = _arr(b['fit_t'])
            item['fit_db'] = _arr(b['fit_db'])
        res['band_data'].append(item)
    return res


# --------------------------------------------------------------------------- #
# Overlap: loss factor, modal overlap, density and mass band by band
# --------------------------------------------------------------------------- #

CURVE_MAX_POINTS = 4096
"""Most points of a line's mobility curve sent to the app."""

_OVERLAP_CACHE = {}
"""The last request's ``{'key': str, 'value': (OverlapResult, time_record,
pooled_refused)}``; empty before the first call. See the module docstring."""

_OVERLAP_STALE = ('Overlap needs a newer engine: the loaded pydvma wheel has no '
                  'overlap tool. Reload once builds settle.')

# LineResult fields never sent: the band statistics and the direct field
# (``Y_dir`` goes as ``y_dir_db``), which the app does not draw.
_OVERLAP_SKIP = ('r', 's', 'Y_dir')


def _overlap_module():
    """Import ``pydvma.overlap``, or raise the stale-wheel error.

    Raises:
        ValueError: the module is missing, or lacks ``looks_like_impulse``
            (an engine wheel older than the app).
    """
    try:
        from pydvma import overlap
    except Exception:
        raise ValueError(_OVERLAP_STALE) from None
    if not hasattr(overlap, 'looks_like_impulse'):
        raise ValueError(_OVERLAP_STALE)
    return overlap


def _scalar(x):
    """A scalar as JSON-clean Python: NaN to None, +/-inf to 'inf' / '-inf'.

    Booleans, integers, strings and None pass through; numpy scalars become
    Python ones.
    """
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        x = float(x)
        if x != x:
            return None
        if x in (float('inf'), float('-inf')):
            return 'inf' if x > 0 else '-inf'
        return x
    return x


def _peak_curve(f, y, max_points):
    """Decimate a curve to at most ``max_points`` points, keeping its peaks.

    Unchanged when ``y.size <= max_points``. Otherwise ``max_points // 2``
    buckets of consecutive bins each keep their minimum and their maximum,
    in index order, so a narrow peak or notch survives. NaN bins are never
    picked unless a whole bucket is NaN (then its first bin stands).

    Returns ``(f, y)``, the decimated axis and values.

    Args:
        f: the frequency axis.
        y: the values, one per bin.
        max_points: the most points to return.
    """
    f = np.asarray(f, dtype=float)
    y = np.asarray(y, dtype=float)
    n = y.size
    if n <= max_points:
        return f, y
    k = -(-n // max(1, max_points // 2))          # bins per bucket
    nb = -(-n // k)
    pad = np.full(nb * k, np.nan)
    pad[:n] = y
    b = pad.reshape(nb, k)
    lo = np.where(np.isnan(b), np.inf, b).argmin(axis=1)
    hi = np.where(np.isnan(b), -np.inf, b).argmax(axis=1)
    base = np.arange(nb) * k
    idx = np.unique(np.concatenate([base + lo, base + hi]))
    return f[idx], y[idx]


def _overlap_key(lines, settings, fit):
    """Hash an overlap request: its settings, every line and the fit matrix.

    Returns a hex digest (``hashlib.blake2b``) over ``settings`` as sorted
    JSON, each line's label, unit and fit column and the bytes of every
    array it carries, and the fit matrix's shape and bytes.

    Args:
        lines: the ``lines`` payload of the ops.
        settings: a JSON-clean dict of the request's other arguments.
        fit: the ``fit`` payload, or None.
    """
    h = hashlib.blake2b(digest_size=16)

    def put(x):
        h.update(repr(x).encode())
        h.update(b'\x00')

    def put_arr(a):
        if a is None:
            put(None)
            return
        a = np.ascontiguousarray(np.asarray(a, dtype=np.float64))
        put(a.size)
        h.update(a.tobytes())

    put(json.dumps(settings, sort_keys=True))
    for ln in lines:
        put(_get(ln, 'label'))
        put(_get(ln, 'unit'))
        put(_get(ln, 'fit_column'))
        put_arr(_get(ln, 'freq_axis'))
        put_arr(_get(ln, 'tf'))
        put_arr(_get(ln, 'coherence'))
        t = _get(ln, 'time')
        if t:
            put(_get(t, 'fs'))
            put_arr(_get(t, 'force'))
            put_arr(_get(t, 'response'))
        else:
            put(None)
    M = _get(fit, 'M') if fit else None
    if M:
        put(list(_get(M, 'shape') or []))
        put_arr(_get(M, 'data'))
    else:
        put(None)
    return h.hexdigest()


def _overlap_inputs(overlap, lines, fit):
    """Build the core's arguments from the app's line payloads.

    Returns ``(tfs, records, modal_data, modal_channel, time_record)``:
    one one-column ``TfData`` per line, the matching ``TimeData`` or None
    (only for a record whose force looks like an impulse), a ``ModalData``
    or None, the per-line fit columns (or None without a fit), and one bool
    per line saying its record was used.

    Args:
        overlap: the ``pydvma.overlap`` module.
        lines: the ``lines`` payload.
        fit: the ``fit`` payload, or None.
    """
    tfs, records, used, columns = [], [], [], []
    fs0 = None
    for i, ln in enumerate(lines):
        f = np.asarray(_get(ln, 'freq_axis'), dtype=np.float64).ravel()
        H = _complex_grid(_get(ln, 'tf'), 1)
        coh = _get(ln, 'coherence')
        coh = None if coh is None else np.asarray(coh, dtype=np.float64).reshape(-1, 1)
        fs = 2.0 * float(f[-1]) if f.size else 1.0
        fs0 = fs if fs0 is None else fs0
        st = _settings(fs, 2)
        st.ch_in = 0
        st.ch_out_set = [1]
        unit = _get(ln, 'unit')
        tf = datastructure.TfData(f, H, coh, st, units=None if unit is None else [unit],
                                  test_name=_get(ln, 'label'))
        tfs.append(tf)
        rec = None
        t = _get(ln, 'time')
        if t:
            force = np.asarray(_get(t, 'force'), dtype=np.float64).ravel()
            resp = np.asarray(_get(t, 'response'), dtype=np.float64).ravel()
            tfs_fs = float(_get(t, 'fs'))
            if overlap.looks_like_impulse(force) and force.size == resp.size:
                rec = datastructure.TimeData(np.arange(force.size) / tfs_fs,
                                             np.column_stack([force, resp]),
                                             _settings(tfs_fs, 2))
        records.append(rec)
        used.append(rec is not None)
        col = _get(ln, 'fit_column')
        columns.append(None if col is None else int(col))
    md = None
    M = _get(fit, 'M') if fit else None
    if M:
        md = _rebuild_modal(M, _settings(fs0 or 1.0, 1))
    return tfs, records, md, (columns if md is not None else None), used


def _overlap_result(lines, measurement_type, fallback_type, frf_kind, bands,
                    spacing, alpha, band_decay, pooled, f_min, f_max, fit):
    """Compute (or fetch from the cache) the overlap estimate of a request.

    Returns ``(OverlapResult, time_record, pooled_refused)``. When ``pooled``
    is asked for and the core refuses ("pooled needs ..."), the estimate is
    recomputed unpooled and the core's message is returned as
    ``pooled_refused``; every other error propagates.
    """
    overlap = _overlap_module()
    lo, hi = _opt_float(f_min), _opt_float(f_max)
    f_range = (lo, hi) if lo is not None and hi is not None else None
    settings = {'measurement_type': measurement_type, 'fallback_type': fallback_type,
                'frf_kind': frf_kind, 'bands': bands, 'spacing': spacing,
                'alpha': float(alpha), 'band_decay': bool(band_decay),
                'pooled': bool(pooled),
                'f_range': None if f_range is None else list(f_range)}
    key = _overlap_key(lines, settings, fit)
    if _OVERLAP_CACHE.get('key') == key:
        return _OVERLAP_CACHE['value']
    tfs, records, md, columns, used = _overlap_inputs(overlap, lines, fit)
    args = dict(channel=0, measurement_type=measurement_type, frf_kind=frf_kind,
                bands=bands, f_range=f_range, spacing=spacing, alpha=float(alpha),
                band_decay=bool(band_decay), modal_data=md, modal_channel=columns,
                time_data=records, fallback_type=fallback_type)
    refused = ''
    try:
        result = overlap.estimate_overlap(tfs, pooled=bool(pooled), **args)
    except ValueError as e:
        if not (pooled and str(e).startswith('pooled needs')):
            raise
        refused = str(e)
        result = overlap.estimate_overlap(tfs, pooled=False, **args)
    value = (result, used, refused)
    _OVERLAP_CACHE.clear()
    _OVERLAP_CACHE.update({'key': key, 'value': value})
    return value


def _overlap_out(x):
    """Marshal a result value: arrays through ``_arr``, scalars through ``_scalar``.

    Dicts recurse; lists and tuples recurse element by element (strings stay
    strings); numpy scalars and Python scalars go through ``_scalar``.
    """
    if isinstance(x, dict):
        return {str(k): _overlap_out(v) for k, v in x.items()}
    if isinstance(x, np.ndarray):
        return _arr(x)
    if isinstance(x, (list, tuple)):
        return [_overlap_out(v) for v in x]
    return _scalar(x)


def _overlap_line(overlap, result, line, k):
    """One line's dict of the result, or the pooled one when ``k`` is None.

    Every public ``LineResult`` field goes out under its name (``r``, ``s``
    and ``Y_dir`` excepted) with ``y_dir_db`` added; a real line also gets
    ``curve_f`` and ``curve_db``, its mobility in dB inside the result's
    ``f_range`` decimated by ``_peak_curve``.
    """
    out = {}
    for fld in dataclasses.fields(line):
        if fld.name in _OVERLAP_SKIP or fld.name.startswith('_'):
            continue
        out[fld.name] = _overlap_out(getattr(line, fld.name))
    with np.errstate(divide='ignore', invalid='ignore'):
        out['y_dir_db'] = _arr(20.0 * np.log10(np.abs(np.asarray(line.Y_dir))))
    if k is not None:
        f, Y = overlap.line_mobility(result, k)
        lo, hi = result.settings['f_range']
        sel = (f >= lo) & (f <= hi)
        with np.errstate(divide='ignore', invalid='ignore'):
            db = 20.0 * np.log10(np.abs(Y[sel]))
        cf, cdb = _peak_curve(f[sel], db, CURVE_MAX_POINTS)
        out['curve_f'] = _arr(cf)
        out['curve_db'] = _arr(cdb)
    return out


def calc_overlap(lines, measurement_type='auto', fallback_type='acc', frf_kind='auto',
                 bands='third-octave', spacing='wl', alpha=3.0, band_decay=False,
                 pooled=False, f_min=None, f_max=None, fit=None):
    """Loss factor, modal overlap, modal density and mass band by band.

    Wraps ``pydvma.overlap.estimate_overlap`` (experimental). Each entry of
    ``lines`` is a dict: ``label``, ``freq_axis`` (float64), ``tf``
    (float64, interleaved re/im, calibrated as displayed) and optionally
    ``coherence`` (same length as ``freq_axis``), ``unit``, ``time``
    (``{'fs', 'force', 'response'}``, used only when the force looks like an
    impulse) and ``fit_column`` (the column of the fit that belongs to the
    line). ``fit`` is None or ``{'M': <modal matrix>}``. ``f_range`` is
    ``(f_min, f_max)`` only when both are finite.

    Returns a dict: ``fc``, ``f_lo``, ``f_hi`` (arrays), ``bands``,
    ``settings`` (JSON-clean), ``lines`` (one dict per line holding every
    public ``LineResult`` field, plus ``y_dir_db``, ``curve_f`` and
    ``curve_db``), ``pooled`` (one such dict without the curve, or None),
    ``pooled_refused`` ('' or the core's reason pooling was refused, in
    which case the result is the unpooled one) and ``time_record`` (one
    bool per line, True when its time record was used).

    Raises:
        ValueError: the core refuses the request (other than pooling), or
            the loaded wheel has no overlap tool.

    Args:
        lines: the line payloads described above.
        measurement_type: 'auto', 'acc', 'vel' or 'dsp'.
        fallback_type: the type 'auto' resolves to when the FRF suggests none.
        frf_kind: 'auto', 'point' or 'transfer'.
        bands: 'octave' or 'third-octave'.
        spacing: 'wl', 'random' or 'even'.
        alpha: mode-shape kurtosis.
        band_decay: also estimate the loss factor from each band's decay.
        pooled: also pool the lines (refused, with a reason, when they differ).
        f_min: lower end of the band range in Hz, or None.
        f_max: upper end of the band range in Hz, or None.
        fit: None or ``{'M': <modal matrix>}``.
    """
    overlap = _overlap_module()
    result, used, refused = _overlap_result(
        lines, measurement_type, fallback_type, frf_kind, bands, spacing, alpha,
        band_decay, pooled, f_min, f_max, fit)
    return {
        'fc': _arr(result.fc), 'f_lo': _arr(result.f_lo), 'f_hi': _arr(result.f_hi),
        'bands': result.bands,
        'settings': overlap._json(result.settings),
        'lines': [_overlap_line(overlap, result, ln, k) for k, ln in enumerate(result.lines)],
        'pooled': None if result.pooled is None else _overlap_line(overlap, result,
                                                                   result.pooled, None),
        'pooled_refused': refused,
        'time_record': list(used),
    }


def calc_overlap_evidence(lines, band, line, measurement_type='auto', fallback_type='acc',
                          frf_kind='auto', bands='third-octave', spacing='wl', alpha=3.0,
                          band_decay=False, pooled=False, f_min=None, f_max=None, fit=None):
    """The arrays behind one band's overlap estimate (``overlap.evidence``).

    Takes the arguments of ``calc_overlap`` plus the band and line asked
    about. The estimate comes from the engine's cache when the request is
    the one ``calc_overlap`` just answered, and is recomputed otherwise.

    Returns the evidence dict with arrays through ``_arr``, ``curve`` and
    ``curve['others']`` as dicts of arrays and scalars through ``_scalar``.

    Raises:
        ValueError: the core refuses the request, or the band or line does
            not exist.

    Args:
        lines: the line payloads of ``calc_overlap``.
        band: the band's index.
        line: the line's index, or 'pooled'.
        measurement_type: 'auto', 'acc', 'vel' or 'dsp'.
        fallback_type: the type 'auto' resolves to when the FRF suggests none.
        frf_kind: 'auto', 'point' or 'transfer'.
        bands: 'octave' or 'third-octave'.
        spacing: 'wl', 'random' or 'even'.
        alpha: mode-shape kurtosis.
        band_decay: also estimate the loss factor from each band's decay.
        pooled: also pool the lines.
        f_min: lower end of the band range in Hz, or None.
        f_max: upper end of the band range in Hz, or None.
        fit: None or ``{'M': <modal matrix>}``.
    """
    overlap = _overlap_module()
    result, _, _ = _overlap_result(
        lines, measurement_type, fallback_type, frf_kind, bands, spacing, alpha,
        band_decay, pooled, f_min, f_max, fit)
    which = line if line == 'pooled' else int(line)
    return _overlap_out(overlap.evidence(result, int(band), which))


# --------------------------------------------------------------------------- #
# Schoukens BLA — noise/nonlinearity separation (the "Nonlin" stage)
# --------------------------------------------------------------------------- #

def _bla_run_spec(run_spec):
    """Normalise a BlaRunSpec payload into plain Python types.

    ``analysis.calculate_bla`` indexes ``run_spec`` directly with
    ``[...]``/``.get(...)`` (it is core pydvma, oblivious to pyodide). But
    ``run_spec`` is a payload value NESTED inside the op's top-level kwargs
    dict, so — per the module docstring / ``_get()`` — it (and its nested
    ``multisine`` sub-dict) crosses the FFI as a JsProxy tree rather than a
    real dict: a plain-object JsProxy supports attribute access but not
    ``[...]``/``.get(...)``, so handing it to ``analysis.calculate_bla``
    unchanged would raise. BlaRunSpec's schema is small and fixed, so this
    is written as explicit named-field extraction with ``_get()`` (the same
    style ``_build_fit_specs``/``calc_best_match`` use for their nested
    per-set payloads) rather than generic recursive reflection.

    ``x_channels``/``resp_channels`` are themselves JS ARRAYS once pulled out
    of ``run_spec``/left alone — pyodide's JsProxy for an Array-like JS value
    DOES support indexing/iteration/``len()`` directly (see
    ``calc_best_match``'s ``freq_range`` handling), unlike a plain object, so
    they can be listed/coerced without a further ``_get()`` per element.
    """
    ms = _get(run_spec, 'multisine')
    multisine = {
        'n_samples': int(_get(ms, 'n_samples')),
        'k1': int(_get(ms, 'k1')),
        'k2': int(_get(ms, 'k2')),
        'p_periods': int(_get(ms, 'p_periods')),
        't_periods': int(_get(ms, 't_periods')),
        'seed': int(_get(ms, 'seed')),
        'amp_rms': float(_get(ms, 'amp_rms')),
        'n_exc': int(_get(ms, 'n_exc')),
        'M': int(_get(ms, 'M')),
    }
    x_channels = _get(run_spec, 'x_channels')
    resp_channels = _get(run_spec, 'resp_channels')
    return {
        'multisine': multisine,
        'x_mode': _get(run_spec, 'x_mode'),
        # `not x_channels` catches Python None, a JS-null proxy, AND a
        # (JS-array-proxied) empty list — a real non-empty array is truthy,
        # mirroring `calc_best_match`'s identical `not freq_range` guard.
        'x_channels': None if not x_channels else [int(c) for c in x_channels],
        'resp_channels': [int(c) for c in (resp_channels or [])],
        'fs': float(_get(run_spec, 'fs')),
    }


def calc_bla(time_arrays, run_spec):
    """Schoukens best-linear-approximation glue op (the "Nonlin" stage).

    ``time_arrays`` mirrors ``calc_tf_averaged``'s ensemble contract
    EXACTLY: a LIST of ``{time_axis, time_data, n_channels, fs}`` payloads —
    the same flat-array shape every time-data op takes (see ``_time_data``) —
    one per capture of the BLA run, in ``analysis.calculate_bla``'s required
    ``[(m, e) for m in range(M) for e in range(n_exc)]`` order (realisation
    OUTER, experiment INNER). A plain Python/JS list preserves order exactly,
    so no extra (m, e) tagging is needed to carry it; a wrong LENGTH is
    caught by ``analysis.calculate_bla`` (``M*n_exc`` mismatch), a wrong
    ORDER is not — the caller (``webui/src/lib/stores/bla.ts``) must build
    the list in run order, same caveat as the engine function's own
    docstring. Each element is a nested payload value, so — unlike
    ``calc_tf_averaged``'s direct ``s['time_axis']`` indexing — its fields
    are pulled with ``_get()`` (the CRITICAL repo gotcha: a nested
    plain-object payload value is a JsProxy without ``[...]`` support).

    ``run_spec`` is the BlaRunSpec dict described on
    ``analysis.calculate_bla`` — see ``_bla_run_spec`` for how its nested
    JsProxy tree is normalised to plain Python before the call.

    Builds one ``TimeData`` per capture (minimal ``MySettings(fs,
    channels)``, same construction every other op uses) and calls
    ``analysis.calculate_bla``. Any ``ValueError`` it raises (wrong capture
    count, too few realisations/periods, a bad excited-bin range, an
    out-of-range channel, a singular input matrix, an oversized WASM buffer)
    propagates with its own message unchanged, same as every other op's
    compute errors. A stale engine wheel predating ``calculate_bla`` raises a
    clear "needs a newer engine" message instead of an opaque
    ``AttributeError`` (the ``calc_sono``/``calc_damping_bands`` guard
    pattern).

    Returns a list of ``n_exc`` dicts, ONE PER EXCITATION, each shaped
    EXACTLY like ``calc_tf_averaged``'s return —
    ``{'freq_axis': _arr, 'tf_data': _arr (complex, (n_k, n_resp)),
    'coherence': None}`` (BLA sets carry no coherence; the sigma pair is the
    quality measure instead — always ``None`` here) — so the UI can render a
    BLA set through the exact same TF path as an ordinary TF, PLUS three keys
    ``stores/bla.ts`` (landing) and the σ overlay (``plot/model.ts``) build on:
      - ``bla_sigma_nl`` (_arr, real, same shape as ``tf_data``): per-
        realisation nonlinear-distortion standard deviation in LINEAR FRF
        units (same units as ``abs(tf_data)``) — ready for
        ``20*log10(sigma)`` straight onto the dB axis, no further sqrt.
      - ``bla_sigma_n`` (_arr, real, same shape): per-realisation
        measurement-noise standard deviation, same units/reading.
      - ``bla`` (plain JSON dict): the run spec `analysis.calculate_bla`
        attached to this excitation's TfData (run spec fields plus
        ``excited_bins`` and ``q``) — already JSON-clean (numpy scalars
        stripped), safe to store verbatim as the item's ``.dvma`` meta.
        ONE caveat on "verbatim": in commanded-x mode ``x_channels`` is
        ``None``, which ``toJs`` renders as ``undefined`` and
        ``JSON.stringify`` then DROPS from the manifest — so a saved
        commanded run's meta has no ``x_channels`` key at all. Nothing is
        lost (``x_mode: 'commanded'`` already says the drive was
        regenerated, and `calculate_bla` reads ``x_channels`` only in the
        measured branch), but a reader must not treat the key as mandatory.
    """
    if not hasattr(analysis, 'calculate_bla'):
        raise ValueError(
            'BLA needs a newer engine: the loaded pydvma wheel has no '
            'calculate_bla. Reload once builds settle.'
        )
    tdl = [
        _time_data(_get(s, 'time_axis'), _get(s, 'time_data'),
                   _get(s, 'n_channels'), _get(s, 'fs'))
        for s in time_arrays
    ]
    spec = _bla_run_spec(run_spec)
    tf_list = analysis.calculate_bla(tdl, spec)
    return [
        {
            'freq_axis': _arr(tf.freq_axis),
            'tf_data': _arr(tf.tf_data),
            'coherence': None if tf.tf_coherence is None else _arr(tf.tf_coherence),
            'bla_sigma_nl': _arr(tf.bla_sigma_nl),
            'bla_sigma_n': _arr(tf.bla_sigma_n),
            'bla': tf.bla,
        }
        for tf in tf_list
    ]
