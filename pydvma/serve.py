"""``pydvma serve`` — the local acquisition bridge server.

This module hosts a tiny, dependency-light server that lets the
no-install browser UI (``webui/``) drive **real** acquisition hardware
on the user's machine.  The browser normally captures audio through the
Web Audio API; when it is opened *through* ``pydvma serve`` it instead
talks a small WebSocket protocol to this process, which wraps pydvma's
existing acquisition surface (`pydvma.streams`, `pydvma.acquisition`)
verbatim.  Everything a soundcard/NI recorder can do — configure a
stream, watch a live oscilloscope feed, log a triggered capture — is
exposed over one port.

Design constraints (locked by the Wave-B brief,
``dev/plans/2026-07-07-waveB-serve-bridge-brief.md``):

* **One port, one origin.**  A single :func:`websockets.asyncio.server.serve`
  listener on ``127.0.0.1`` (loopback only — no auth, lab-local stance).
  ``GET /ws`` upgrades to the control WebSocket documented below;
  ``GET /engine`` upgrades to the SEPARATE native engine-ops WebSocket —
  its own binary-frame protocol, documented in full in
  :mod:`pydvma.engine_host` (that module's docstring is the normative
  spec, shared with the JS mirror) — dispatched straight to
  :func:`engine_host.handle_connection` before any of the ``_Connection``
  bridge-protocol machinery below runs; every other ``GET`` is handled by
  :meth:`BridgeServer._process_request`, which serves the built UI
  (``--ui-dir``, defaulting to the dev checkout's ``<repo>/webui/dist``
  or, in an installed wheel, the packaged ``pydvma/_webui`` — see
  :func:`_resolve_ui_dir`) and the ``/config`` launch document.
* **Pure-Python dependency.**  Only ``websockets`` is required (the
  ``[serve]`` extra); it has zero transitive deps and works under the
  base install everywhere pydvma runs.
* **``streams.py`` / ``acquisition.py`` are used unchanged.**  This
  module is purely additive; it never edits the recorder classes.

Protocol v1
===========

The WebSocket carries two frame kinds:

* **Text frames = JSON control messages** (client⇄server RPC).
* **Binary frames = sample/​container payloads** (server→client), each
  prefixed with a fixed 20-byte little-endian header (see below).

Client → server (``{"type": ...}``):

===============  ==================================================
``hello``        → server replies ``capabilities``
``configure``    ``{settings: {...}}`` — whitelisted MySettings kwargs
                 (see :data:`_SETTINGS_WHITELIST`); builds a MySettings
                 and calls ``streams.start_stream``; replies ``status``
``start_monitor``  begin the ~30 Hz incremental oscilloscope feed
``stop_monitor``   stop the feed
``log``          ``{duration, pretrigger|null, output?, test_name?}`` —
                 runs ``acquisition.log_data`` in a worker thread;
                 replies ``log_result`` then a binary ``.dvma``
                 container frame. Dispatched as a background task so
                 the connection keeps reading during the capture; a
                 second concurrent ``log`` is refused with ``error``.
                 See "Output / stimulus", "Pretrigger status events"
                 and "Cancelling" below.
``cancel``       stop the in-flight log, or (if none) the monitor —
                 see "Cancelling" below
``settings_applied``  ``{id, ok, reason?, notes?}`` — the tab's answer to
                 an ``apply_settings`` push (see "Settings pushed from
                 Python" below)
===============  ==================================================

Server → client:

* ``capabilities`` — ``{v, backends, devices:{soundcard, nidaq},
  fs_ladders, max_channels, device_caps, default_input, default_output,
  default_driver, pretrigger, ao, engine}``.  All keys
  are stable across the additive Wave-C growth; ``v`` stays ``1``.
  ``engine`` is ``{v, pydvma, journal}`` — the separate ``/engine``
  websocket's own protocol version, the pydvma version answering it (see
  the module docstring's route enumeration above and
  :mod:`pydvma.engine_host`), and whether this server owns a
  :class:`pydvma.journal.SessionJournal` (stage 3 of the native-engine
  arc — always ``True`` as of this version; capability-gated so an old
  app build simply never sends a ``journal_*`` op).
  ``fs_ladders`` and ``max_channels`` are now **per-device maps** keyed
  by ``"<driver>:<index>"`` (e.g. ``"soundcard:0"``, ``"nidaq:0"``):
  ``fs_ladders[id]`` is a list of candidate sample rates and
  ``max_channels[id]`` is ``{input, output}``.  ``device_caps[id]`` is
  a richer per-device object (soundcard: max in/out channels, default
  samplerate, candidate rates, ``ao``; NI: ``ai_max_rate``,
  ``ai_min_rate``, ``simultaneous``, ``ao_max_rate``, ``iepe_supported``
  / ``iepe_currents``, ``terminal_configs``, ``ao``).  Each ``nidaq``
  device entry also carries its cap object inline under ``caps`` (an
  additive key — the pre-existing enumerate fields are unchanged).
  ``ao`` (top-level) is ``True`` when any backend can output.
  ``default_input`` / ``default_output`` name the device the OS treats
  as default — ``{driver, index, name, hostapi}``, or ``null`` when
  there is none to report (no ``sounddevice``, no PortAudio host, or a
  default index outside the current enumeration).  Only the soundcard
  backend has such a notion; NI does not.  ``default_driver`` is this
  server's ``--driver`` (``'auto'``, ``'mock'``, ``'soundcard'`` or
  ``'nidaq'``): what a ``configure`` naming no device records from (see
  :func:`resolve_default_device`) — under ``'auto'`` the OS default
  input on its recommended backend, under an explicit driver that
  backend's own default — so the app can show its Default row as the
  device it really is.
* ``status`` — acknowledgement of ``configure`` / monitor lifecycle,
  carries the resolved stream geometry; also the pretrigger arming
  events ``armed`` / ``triggered`` / ``timeout`` (see below).
* ``log_result`` — capture metadata (``nChannels``, ``nSamples``,
  ``fs``, ``testName``, ``byteLength``) immediately followed by the
  ``.dvma`` binary frame.
* ``error`` — ``{message}`` for any rejected request. The client fails
  whatever request is waiting, so it is never used for a notice.
* ``warning`` — ``{message}``: a non-fatal notice (input dropped or
  zero-filled during a capture, a stalled monitor stream, a stimulus
  scaled down to the output rail). The app pins it as a toast; the
  capture or stream it describes carries on and is still delivered.
* ``apply_settings`` — ``{id, settings, source}``: settings pushed from
  Python (see "Settings pushed from Python" below).

Settings pushed from Python
===========================

`pydvma.session.Session.apply_settings` changes the acquisition
settings of an app that is already open. The server
(:meth:`BridgeServer.apply_settings`) first refuses outright, changing
nothing, while any tab's ``log`` is in flight (logging, or armed and
waiting for its trigger). Otherwise it sends every connected tab
``{"type": "apply_settings", "id": n, "settings": {...}, "source":
"notebook"}``, where ``settings`` is a whole ``/config`` document, and
waits up to `APPLY_SETTINGS_ANSWER_TIMEOUT_S` for each tab's
``{"type": "settings_applied", "id": n, "ok": true, "notes": [...]}``,
or ``"ok": false`` with a ``reason`` when the tab is busy in a way only
it can see (a Nonlin run between captures). A tab applies the document
exactly as it applies ``/config`` at boot, so a ``null`` value clears
that setting. Unless every tab that answered refused, the document also
becomes the new ``/config``, so a tab opened later starts from it. An
app build predating this frame ignores it and is counted as not
answering.

Output / stimulus (Wave C)
==========================

The MySettings ``output_*`` fields (``output_device_driver``,
``output_device_index``, ``output_channels``, ``output_channels_spec``,
``output_fs``, ``output_VmaxNI``, ``output_VmaxSC``,
``use_output_as_ch0``) are ordinary constructor kwargs, so they flow in
through the normal ``configure.settings`` whitelist — no protocol change
needed.  The stimulus *waveform* is described separately, in an optional
``output`` object on the ``log`` message::

    {"type": "log", "duration": 2.0, "pretrigger": null,
     "output": {"type": "sweep", "amp": 0.1, "f1": 20, "f2": 2000,
                "duration": 1.0}}

``type`` is one of ``sweep`` / ``gaussian`` / ``uniform`` (``white`` is
accepted as an alias for ``uniform``; ``none`` / ``null`` = no output);
``amp`` is in volts; ``f1`` / ``f2`` are the sweep endpoints or the
noise band-pass corners in Hz; ``duration`` defaults to the log
duration.  Keys outside ``{type, amp, f1, f2, duration}`` are rejected.
When present, the server builds the waveform with
``acquisition.signal_generator`` (rejecting ``max(f1,f2) > fs/2`` with a
clear Nyquist error, mirroring the Qt logger's ``create_output_signal``)
and hands it to ``acquisition.log_data(..., output=y)`` exactly the way
``gui.LogDataThread`` does — including the ``use_output_as_ch0`` prepend.

Pretrigger status events (Wave C)
=================================

When a ``log`` arms a pretrigger (``pretrigger`` carries a non-null
``samples``), the connection pushes lifecycle ``status`` frames so the
UI can show an "armed / waiting for trigger" state:

* ``{event: "armed"}`` — emitted immediately, before the blocking
  capture starts.
* ``{event: "triggered"}`` — emitted (once) if the recorder's
  ``trigger_detected`` flag is observed to flip ``True`` while the
  capture runs.  A companion asyncio task polls that flag at
  :data:`PRETRIG_POLL_HZ` (~10 Hz) from the event loop while the capture
  blocks in the executor thread.  On the soundcard path that flag now
  flips within one chunk of the physical crossing (``streams.Recorder``
  runs a two-phase trigger — ``trigger_detected`` at the crossing,
  ``capture_complete`` when the window is full), so this event marks
  the event rather than the end of the capture.  Best-effort: on a
  fast trigger the flag may be reset by ``log_data`` before a poll sees
  it — the authoritative outcome is always the ``log_result``.
* ``{event: "timeout"}`` — emitted if the arming window closed without
  ``trigger_detected`` ever being seen (the ``pretrig_timeout``
  fallback in ``log_data``, which bounds the wait for the CROSSING
  only — a capture longer than the timeout is not cut short).
  ``MockRecorder`` never triggers, so the mock backend always
  exercises this path — armed → timeout → log_result.

Cancelling
==========

``cancel`` means "stop the capture" while a ``log`` is in flight, and
"stop the monitor" otherwise:

* **With a log running.**  The capture is stopped cooperatively — the
  worker thread cannot be killed, so a ``threading.Event`` is set and
  ``acquisition.log_data`` unwinds (stopping any stimulus it started)
  at its next poll.  The client receives ``{event: "cancelled"}``
  **instead of** ``log_result``; no container frame follows.  The
  monitor keeps running: the operator cancelled a capture, not the
  oscilloscope.  This works only because ``log`` is dispatched as a
  background task — awaiting it inline meant the ``cancel`` frame was
  not even read until the capture it was meant to stop had finished.
* **With no log running.**  Unchanged from v1: the monitor feed stops
  and ``{event: "cancelled"}`` acknowledges it.

Binary frame header (little-endian, 20 bytes)::

    offset  type  field        notes
    0       u8    magic        MAGIC (0xDB)
    1       u8    ver          PROTOCOL_VERSION (1)
    2       u8    msgType      1=sample chunk, 2=.dvma container
    3       u8    dtype        0=float32, 255=opaque bytes (container)
    4       u16   streamId     per-connection stream id
    6       u16   nChannels
    8       u32   seq          monotonic per connection
    12      u32   nSamples     samples/channel in this frame
    16      f32   fs           sample rate (Hz)

For ``msgType=1`` the payload is ``nSamples × nChannels`` interleaved
row-major (sample-major, channel-minor) ``float32`` — byte-identical to
the Web-Audio ``MonitorChunk`` the webui monitor store consumes, so a
``BridgeSource`` can hand the store a chunk without reshaping.  For
``msgType=2`` the payload is the raw ``.dvma`` zip bytes (the client
strips the 20-byte header and parses the container natively); the
header's ``nChannels`` / ``nSamples`` / ``fs`` describe the contained
``TimeData`` for convenience.

Incremental monitor scheme
==========================

The webui monitor store (``webui/src/lib/stores/monitor.ts``) owns its
own ring buffer and *appends* every chunk it receives.  If the bridge
re-sent the whole oscilloscope window each tick it would duplicate
samples in that ring.  So the bridge sends only the samples that are
**new since the last tick**.

pydvma's recorders (`streams.Recorder`, `streams.Recorder_NI_nidaqmx`,
`streams.MockRecorder`) expose a fixed-size sliding window
``osc_time_data`` of shape ``(num_chunks*chunk_size, channels)``: each
hardware callback appends the new chunk at the tail (a circular buffer
on the soundcard recorder, unrolled to time order on read; a literal
left-shift on the others), so the *newest* samples are always at the
end and old samples scroll off the front.  The hardware recorders also
keep a monotonic count of the frames they have written into that
window (``osc_samples_seen`` on `streams.Recorder` and
`streams.Recorder_NI_nidaqmx`), and the bridge ships exactly the
samples that count advanced by since its last tick:
``osc_time_data[-n_new:]`` with ``n_new = seen − seen_last`` — the
freshly-delivered tail, read consistently with the count by
:func:`_osc_snapshot`.  A device that delivers late, in bursts or not
at all then shows as a scope that pauses and catches up, which is the
truth.  Until 2026-09-10 the count was estimated from wall-clock time
instead (``n_new = round(fs · Δt)``); with a 2i2 whose USB link
stalled and burst, that re-shipped the same newest stretch tick after
tick, and the browser's scope showed its right half frozen while the
left half scrolled and wobbled (3C6 lab).  The wall-clock estimate
survives as :class:`_MonitorCursor`, the fallback for a recorder
without the counter (`streams.MockRecorder`, whose window is static).

**Stalls.**  When a counting recorder delivers nothing for
:data:`MONITOR_STALL_S`, the bridge sends one ``warning`` frame saying so
(it pins as a toast in the app) — a frozen scope with no explanation
is exactly what the operator must not be left with — and says nothing
more until samples flow again.

**Overrun / drop-oldest.**  If a tick is delayed so long that the
new-sample count exceeds the whole window (``buffer_len``), the older
samples have already scrolled off and are unrecoverable — the count is
capped at ``buffer_len`` and only the newest window's worth is shipped,
silently dropping the oldest missed samples (the same drop-oldest
semantics as the ring buffer itself).

CLI
===

Console script ``pydvma-serve`` and ``python -m pydvma.serve`` both call
:func:`main`.  Flags: ``--port`` (default :data:`DEFAULT_PORT`),
``--ui-dir``, ``--settings`` (a JSON file pre-loaded for ``/config``),
``--driver`` (default ``auto``: a configure that names no device
records from the OS default input soundcard when there is one, else the
mock generator; ``mock``/``soundcard``/``nidaq`` force a backend, the
latter two requiring their extras), ``--open`` (open a browser at the
served UI).
"""
from __future__ import annotations

import argparse
import asyncio
import atexit
import contextlib
import importlib.resources
import inspect
import io
import json
import logging
import math
import mimetypes
import os
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import types
import warnings
import webbrowser
from pathlib import Path
from typing import Any

import numpy as np

from . import acquisition
from . import _soundcard_specs
from . import container
from . import datastructure
from . import engine_host
from . import journal as journal_mod
from . import savefolder as savefolder_mod
from . import options
from . import streams
from . import _ni_backend

# ---- protocol constants ----

#: Magic byte at offset 0 of every binary frame (a sanity check the
#: client verifies before trusting the header).  The Wave-B brief wrote
#: it mnemonically as ``0xDV``; ``DV`` is not a valid hex byte, so the
#: concrete on-wire value is 0xDB and both sides use this constant.
MAGIC = 0xDB
#: Protocol version stamped into the header and reported in ``capabilities``.
PROTOCOL_VERSION = 1

MSG_CHUNK = 1       #: binary msgType — a sample chunk (float32 payload)
MSG_CONTAINER = 2   #: binary msgType — a ``.dvma`` container (zip payload)

DTYPE_F32 = 0       #: header dtype — interleaved little-endian float32
DTYPE_BYTES = 255   #: header dtype — opaque bytes (container payload)

#: ``struct`` format for the 20-byte little-endian header.
_HEADER_STRUCT = struct.Struct('<BBBBHHIIf')
HEADER_SIZE = _HEADER_STRUCT.size  # 20

#: Inbound message ceiling on ``/ws`` (bytes). Its frames are small JSON
#: control messages, so this is generous; a ceiling stays worth keeping
#: because ``/ws`` is reachable cross-origin by design (the app's
#: ``?bridge=`` dev/e2e flow, see the module docstring). A bigger message
#: closes the socket with 1009.
WS_MAX_MESSAGE_BYTES = 256 * 1024 * 1024

#: Inbound message ceiling on ``/engine`` (bytes), set per connection at
#: the handshake (`BridgeServer._process_request`). Its frames carry whole
#: captures (every calc op sends the set's time data) and whole session
#: documents (``journal_set``, ``files_save``): a 5 minute, 4 channel
#: recording at 48 kHz is ~0.58 GB of float64 with its time axis, which the
#: old shared 256 MiB cap refused by closing the socket (1009), killing the
#: calc and every later one. 4 GiB is the largest document the browser can
#: build at all (fflate writes no zip64), so it refuses nothing the app can
#: send, while still bounding what any page that opens this socket can make
#: the server hold. The app checks the same number before sending
#: (``ENGINE_FRAME_MAX_BYTES`` in ``webui/src/lib/worker/frames.ts``).
ENGINE_MAX_MESSAGE_BYTES = 4 * 1024 ** 3


def _set_inbound_cap(connection, max_bytes):
    """Set one websocket connection's inbound message ceiling.

    ``websockets`` takes ``max_size`` per SERVER; the per-path ceiling is
    applied here, on the connection's protocol, before the handshake
    response is sent, so no frame can arrive under the server-wide value.
    The protocol reads the attribute afresh for every frame it parses
    (``max_message_size`` since websockets 15, ``max_size`` before).

    Args:
        connection (websockets.asyncio.server.ServerConnection): the
            connection being opened.
        max_bytes (int or None): the ceiling in bytes; None for none.
    """
    protocol = connection.protocol
    if hasattr(protocol, 'max_message_size'):
        protocol.max_message_size = max_bytes
    else:
        protocol.max_size = max_bytes


# ---- server config defaults ----

DEFAULT_PORT = 8760
DEFAULT_HOST = '127.0.0.1'
#: Monitor feed cadence (frames/second).  Decision #3: ~30 Hz.
MONITOR_HZ = 30.0

#: Seconds a counting recorder may deliver nothing before the monitor
#: tells the client the stream has stalled (one ``warning`` frame per
#: stall). Two seconds is far beyond any host's callback jitter and
#: short enough that a wedged USB interface is reported while the
#: operator is still looking at the scope.
MONITOR_STALL_S = 2.0
#: Poll cadence (Hz) for the pretrigger ``trigger_detected`` flag while a
#: pretriggered ``log`` capture blocks in the executor thread.
PRETRIG_POLL_HZ = 10.0
#: Seconds a ``cancel`` waits for the capture worker to unwind before
#: acknowledging anyway.  Cooperative cancellation normally returns in
#: well under a tenth of this; the bound exists for the paths that
#: cannot poll (soundcard playback blocked inside a write).
CANCEL_JOIN_TIMEOUT = 5.0

#: Standard capture sample rates advertised as fs-ladder candidates.  The
#: soundcard backend filters these with ``sd.check_input_settings``; the
#: NI backend bounds them by the device's reported ``ai_min_rate`` /
#: ``ai_max_rate`` (a DSA module snaps a requested rate to its discrete
#: ladder at task-create time — see ``_ni_backend.device_capabilities``).
_STANDARD_RATES = (8000, 11025, 16000, 22050, 32000, 44100, 48000,
                   88200, 96000, 176400, 192000)

#: Low target rates offered BELOW a sound card's own rate floor, on top
#: of :data:`_STANDARD_RATES`.  Nothing here is a rate audio hardware
#: runs — they are DELIVERED rates, reached by capturing at the lowest
#: rate the device can run and decimating behind pydvma's own anti-alias
#: filter (``streams.select_capture_fs`` → ``'lowest-native'`` →
#: ``analysis.resample_to_fs``).
#:
#: They exist because the audio ladder bottoms out at 8 kHz while
#: structural-dynamics work routinely wants a 250 Hz–2.5 kHz span, and a
#: device whose own floor IS 8000 (ESI U24 XL: 8000/16000/32000/44100/
#: 48000) was therefore offered NO decimation target at all — the
#: digital low-pass had nothing it could deliver on the lab's main
#: interface.  **3000 is the 3c6 teaching lab's standard rate** (3 kHz,
#: 30 s, 2 channels), which is why it is on the list despite not being a
#: round number in the audio world: it is the one people actually type.
#:
#: Deliberately NOT merged into :data:`_STANDARD_RATES`, whose other
#: consumer is :func:`_bounded_standard_rates` — the NI fs ladder, where
#: every entry means "the converter clocks there" and is bounded by the
#: device's reported ``ai_min_rate``/``ai_max_rate``.  NI hardware can
#: clock at 500 Hz directly and needs no decimation to reach it, so
#: adding these would only change what the NI list MEANS.  They are also
#: only offered where the device's native ladder is KNOWN: with no
#: ladder, ``select_capture_fs`` returns ``'unknown'`` and the stream is
#: opened at the target itself, which a host API that does not do
#: 500 Hz simply refuses.
_DECIMATED_TARGET_RATES = (500, 1000, 2000, 3000, 4000, 5000)

#: MySettings constructor kwargs the ``configure`` message accepts.
#: Derived from the signature so it stays in sync automatically; any key
#: outside this set is rejected with a clear error.
_SETTINGS_WHITELIST = frozenset(
    name
    for name, p in inspect.signature(options.MySettings.__init__).parameters.items()
    if name != 'self' and p.kind != inspect.Parameter.VAR_KEYWORD
)


#: Kept-open context stack for any UI directory materialised out of a
#: non-filesystem loader (a zip-imported wheel).  Closed at process exit
#: so an extracted temp copy lives exactly as long as the server.
_UI_RESOURCE_STACK = contextlib.ExitStack()
atexit.register(_UI_RESOURCE_STACK.close)


def _repo_default_ui_dir() -> Path:
    """Return the dev-checkout UI dir (``<repo>/webui/dist``).

    Resolved relative to this file so an editable checkout serves the
    freshly built UI.  In an installed wheel this path
    (``site-packages/webui/dist``) does not exist, so resolution falls
    through to the packaged copy — see :func:`_resolve_ui_dir`.
    """
    return Path(__file__).resolve().parents[1] / 'webui' / 'dist'


def _packaged_ui_dir() -> Path | None:
    """Return the UI bundled inside the installed package, or ``None``.

    The built browser UI is staged into ``pydvma/_webui`` (by
    ``scripts/stage_webui.py``) and shipped in the wheel via the
    ``_webui/**/*`` package-data glob.  Located through
    :mod:`importlib.resources` rather than a ``__file__``-relative path so
    it resolves correctly however the package is installed — including a
    zip-imported wheel, where the directory is extracted to a temporary
    location kept alive for the process lifetime.  Returns ``None`` when
    no UI was packaged (e.g. the lean engine wheel), so the caller can
    fall back to the no-UI help page.
    """
    try:
        root = importlib.resources.files('pydvma') / '_webui'
    except (ModuleNotFoundError, TypeError, FileNotFoundError):
        return None
    # Common case: the package is unpacked on disk (regular pip install
    # and editable checkouts alike), so the resource is already a real
    # directory we can serve straight from.
    try:
        on_disk = Path(os.fspath(root))
    except TypeError:
        on_disk = None
    if on_disk is not None:
        return on_disk if on_disk.is_dir() else None
    # Non-filesystem loader (zip-imported wheel): materialise once.
    try:
        if not root.is_dir():
            return None
    except (FileNotFoundError, OSError):
        return None
    extracted = _UI_RESOURCE_STACK.enter_context(importlib.resources.as_file(root))
    return Path(extracted)


def _resolve_ui_dir(explicit: str | None) -> Path | None:
    """Resolve which built UI directory ``pydvma serve`` should serve.

    Priority (decision #3 of the wheel-packaging brief):

    1. an explicit ``--ui-dir`` (returned as given, even if missing — the
       server then shows the no-UI page, surfacing the bad path);
    2. the dev checkout's ``<repo>/webui/dist`` when it exists;
    3. the UI packaged inside the installed wheel (``pydvma/_webui``);
    4. ``None`` — nothing to serve, so the bridge shows its help page.
    """
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    repo = _repo_default_ui_dir()
    if repo.exists():
        return repo
    return _packaged_ui_dir()


# ---- binary frame encoding ----

def _encode_header(msg_type: int, dtype: int, stream_id: int, n_channels: int,
                   seq: int, n_samples: int, fs: float) -> bytes:
    """Pack the fixed 20-byte little-endian binary frame header.

    See the module docstring for the field layout.  All integer fields
    are masked to their on-wire width so a caller passing a Python int
    never overflows ``struct.pack``.
    """
    return _HEADER_STRUCT.pack(
        MAGIC, PROTOCOL_VERSION, msg_type & 0xFF, dtype & 0xFF,
        stream_id & 0xFFFF, n_channels & 0xFFFF,
        seq & 0xFFFFFFFF, n_samples & 0xFFFFFFFF, float(fs),
    )


def encode_chunk(stream_id: int, seq: int, data: np.ndarray, fs: float) -> bytes:
    """Encode a sample chunk (``msgType=1``) as a binary frame.

    Args:
        stream_id: per-connection stream identifier.
        seq: monotonic sequence number for this connection.
        data: ``(n_samples, n_channels)`` array; written row-major
            (interleaved, sample-major) as little-endian float32.
        fs: sample rate in Hz.

    Returns:
        The 20-byte header followed by the interleaved float32 payload.
    """
    data = np.ascontiguousarray(data, dtype='<f4')
    if data.ndim != 2:
        raise ValueError('chunk data must be 2-D (n_samples, n_channels)')
    n_samples, n_channels = data.shape
    header = _encode_header(MSG_CHUNK, DTYPE_F32, stream_id, n_channels,
                            seq, n_samples, fs)
    return header + data.tobytes()


def encode_container(stream_id: int, seq: int, dvma_bytes: bytes,
                     n_channels: int, n_samples: int, fs: float) -> bytes:
    """Encode a ``.dvma`` container (``msgType=2``) as a binary frame.

    The payload is the raw ``.dvma`` zip; the header carries the
    contained ``TimeData``'s channel/sample/rate metadata purely for the
    client's convenience (it can size buffers before parsing).
    """
    header = _encode_header(MSG_CONTAINER, DTYPE_BYTES, stream_id, n_channels,
                            seq, n_samples, fs)
    return header + bytes(dvma_bytes)


def decode_header(frame: bytes) -> dict[str, Any]:
    """Decode the 20-byte binary frame header into a dict.

    Mirrors :func:`_encode_header` for tests and (potential) Python
    clients.  Raises ``ValueError`` if the frame is too short or the
    magic byte is wrong.
    """
    if len(frame) < HEADER_SIZE:
        raise ValueError('frame shorter than the %d-byte header' % HEADER_SIZE)
    (magic, ver, msg_type, dtype, stream_id, n_channels,
     seq, n_samples, fs) = _HEADER_STRUCT.unpack(frame[:HEADER_SIZE])
    if magic != MAGIC:
        raise ValueError('bad magic byte 0x%02X (expected 0x%02X)' % (magic, MAGIC))
    return {
        'magic': magic, 'ver': ver, 'msgType': msg_type, 'dtype': dtype,
        'streamId': stream_id, 'nChannels': n_channels, 'seq': seq,
        'nSamples': n_samples, 'fs': fs,
    }


# ---- incremental monitor cursor ----

def _osc_snapshot(rec) -> tuple[np.ndarray, int | None]:
    """``(window, samples_seen)`` from a recorder, read consistently.

    Returns the recorder's ``osc_time_data`` as a contiguous ``<f4``
    array and its ``osc_samples_seen`` count, or ``None`` for a recorder
    without one (the mock).  The hardware callback writes the ring and
    then advances the count on another thread, so the count is read
    before and after the copy and the copy retried while it moved; a
    count that held still brackets a window holding at least that many
    delivered frames.  If it keeps moving (a very busy callback), the
    last pair is returned — at worst one chunk mis-tiled at a frame
    boundary, the tolerance the monitor has always accepted.
    """
    seen = getattr(rec, 'osc_samples_seen', None)
    if seen is None:
        return np.ascontiguousarray(rec.osc_time_data, dtype='<f4'), None
    before = int(seen)
    for _ in range(4):
        osc = np.ascontiguousarray(rec.osc_time_data, dtype='<f4')
        after = int(rec.osc_samples_seen)
        if after == before:
            return osc, after
        before = after
    return osc, after


class _MonitorCursor:
    """Wall-clock fallback for shipping only *new* oscilloscope samples.

    Used for a recorder with no ``osc_samples_seen`` count (the mock,
    whose window is static): the samples that scrolled in since the
    last tick are estimated from elapsed wall-clock time, ``n_new =
    round(fs · Δt)``.  Hardware recorders count what they deliver and
    the monitor ships exactly that instead — see the module docstring's
    "Incremental monitor scheme" and the drop-oldest overrun rule.

    Bind one cursor to a given ``(fs, buffer_len)``; recreate it if
    either changes (e.g. after a reconfigure mid-monitor).
    """

    def __init__(self, fs: float, buffer_len: int):
        self.fs = float(fs)
        self.buffer_len = int(buffer_len)
        self._t_last: float | None = None

    def start(self, now: float) -> None:
        """Establish the ``t=0`` reference; call once before ``take``."""
        self._t_last = now

    def take(self, now: float) -> tuple[int, bool]:
        """Return ``(n_new, overrun)`` for the interval ending at ``now``.

        ``n_new`` is clamped to ``[0, buffer_len]``; ``overrun`` is True
        when the raw estimate exceeded ``buffer_len`` (older samples had
        already scrolled off and were dropped).  Advances the internal
        clock, so successive calls tile the timeline without overlap.
        """
        if self._t_last is None:
            raise RuntimeError('call start() before take()')
        dt = now - self._t_last
        if dt < 0:
            dt = 0.0
        self._t_last = now
        n = int(round(self.fs * dt))
        overrun = n > self.buffer_len
        if overrun:
            n = self.buffer_len
        if n < 0:
            n = 0
        return n, overrun


# ---- capabilities ----

def _bounded_standard_rates(fs_min, fs_max) -> list[int]:
    """The :data:`_STANDARD_RATES` that fall within ``[fs_min, fs_max]``.

    Either bound may be ``None`` (unbounded on that side).  Best-effort
    fs-ladder candidates for an NI device — see the DSA discrete-ladder
    caveat on ``_ni_backend.device_capabilities``: these are candidates
    inside the reported bounds, not a guarantee that every one is legal
    on a DSA module.
    """
    lo = float(fs_min) if fs_min else 0.0
    hi = float(fs_max) if fs_max else float('inf')
    return [int(r) for r in _STANDARD_RATES if lo <= r <= hi]


def _is_unsupported_rate_error(exc: BaseException) -> bool:
    """True when an exception means "this device will not run that rate".

    PortAudio reports it as ``Invalid sample rate`` / ``PaErrorCode
    -9997`` on stream open, wrapped in a ``PortAudioError``; matching on
    the text keeps this working without importing ``sounddevice`` (which
    is an optional extra) and covers the NI/driver wrappers that quote
    the same phrase.  WDM-KS on Windows conflates the two refusals and
    answers an off-ladder RATE with ``Sample format not supported`` /
    ``-9994`` instead (measured live: a Scarlett 2i2 asked for 3 kHz,
    2026-08-20), so that code is treated the same way — safely, because
    the caller's remedy is "retry at a rate the device does run", and a
    genuine format refusal simply fails again there and propagates.
    Everything else — device busy, wrong channel count, missing driver —
    must keep failing loudly.  See
    :meth:`_Connection._open_live_stream`.
    """
    text = str(exc).lower()
    return ('invalid sample rate' in text or '-9997' in text
            or 'sample format not supported' in text or '-9994' in text)


def _soundcard_native_rates(index: int) -> list[float]:
    """Rates the soundcard device can GENUINELY run, ascending; else ``[]``.

    Answered by the hardware itself where the platform allows it
    (macOS/CoreAudio).  An empty list means "capability unknown", not
    "no rates".

    This exists because ``check_input_settings`` is not a capability
    probe on macOS: it approves every rate CoreAudio would resample to,
    so advertising its verdict puts rates in the UI that the hardware
    cannot run and that the OS then serves with as little as 12 dB of
    alias rejection.  See ``pydvma._coreaudio``.
    """
    settings = types.SimpleNamespace(device_driver='soundcard',
                                     device_index=index)
    try:
        return streams.native_input_rates(settings)
    except Exception:
        return []


def _soundcard_candidate_rates(sd, index: int, max_in: int,
                               default_sr: float) -> list[int]:
    """Sample rates to offer for this soundcard input device.

    Where the device publishes a real rate ladder that is used directly,
    plus the standard rates below its floor AND the low targets in
    :data:`_DECIMATED_TARGET_RATES`, which pydvma reaches by capturing at
    a native rate and decimating behind its own anti-alias filter.  (The
    low targets matter on a device whose floor is already 8 kHz — the
    bottom of the audio ladder — which would otherwise be offered no
    decimation target whatsoever.)  Otherwise falls back to probing each
    standard rate with
    ``sd.check_input_settings`` (cheap — PortAudio answers without
    opening a stream).  The device's ``default_samplerate`` is always
    included.  Output-only devices (``max_in <= 0``) just get their
    default rate.  If the probe API is missing or misbehaves, the full
    standard list is returned unfiltered rather than an empty one.

    The sub-audio decimation targets stay ladder-gated on purpose: with
    no ladder, ``streams.select_capture_fs`` answers ``'unknown'`` and a
    capture at a sub-native target opens the stream AT that rate — which
    the host then refuses — so offering the targets there would offer
    rates nothing can deliver.  (A probe-based fallback for the
    no-ladder case is a TODO.md item; a Windows session whose RDP audio
    stack was churning made it unverifiable in round-12.)
    """
    rates: set[int] = set()
    if default_sr and default_sr > 0:
        rates.add(int(round(default_sr)))
    if max_in <= 0:
        return sorted(rates)
    native = _soundcard_native_rates(index)
    if native:
        # Drop the reported default too if the hardware disowns it: the
        # ladder is the authority, and an unrunnable rate is an
        # unrunnable rate however it got onto the list.
        rates = {r for r in rates if float(r) in native}
        # The device published its real ladder, so trust that over the
        # probe — see `_soundcard_native_rates`. Standard rates BELOW the
        # hardware floor stay on offer because pydvma reaches them by
        # capturing at a native rate and decimating (a 44.1 kHz-floor
        # card can still deliver the 3 kHz a 1.5 kHz-bandwidth lab wants);
        # rates ABOVE the ceiling, or between rungs, are dropped because
        # nothing can produce them.
        floor, ceiling = native[0], native[-1]
        rates |= {int(r) for r in native}
        rates |= {int(r) for r in _STANDARD_RATES
                  if r < floor or (r <= ceiling and float(r) in native)}
        # ...and the sub-audio targets, for the same reason: an 8 kHz
        # floor is still 8 kHz above a 500 Hz modal survey, and only the
        # known-ladder branch can promise the capture-and-decimate path
        # that delivers them. See `_DECIMATED_TARGET_RATES`.
        rates |= {int(r) for r in _DECIMATED_TARGET_RATES if r < floor}
        return sorted(rates)
    checker = getattr(sd, 'check_input_settings', None)
    if checker is None:
        return sorted(rates | {int(r) for r in _STANDARD_RATES})
    try:
        for r in _STANDARD_RATES:
            try:
                checker(device=index, channels=1, samplerate=float(r))
                rates.add(int(r))
            except Exception:
                pass  # unsupported at this rate on this device — skip it
    except Exception:
        # The probe API itself is unusable (signature mismatch, etc.):
        # advertise the full standard list rather than trust it.
        return sorted(rates | {int(r) for r in _STANDARD_RATES})
    return sorted(rates)


def _gain_model_caps(name, neighbours) -> dict[str, Any]:
    """Per-channel-gain fields of a soundcard's caps, empty values if unknown.

    Returns ``per_channel_gain`` (each analogue input has its own gain
    control), ``gain_range_db`` (``{mode: [min, max]}`` or None),
    ``pad_db`` (the switchable pad's attenuation or None),
    ``mode_channels`` (``{mode: [zero-based channels]}`` for modes only
    some inputs have, or None) and ``preferred_fs`` (Hz or None).
    """
    profile = _soundcard_specs.device_profile(name, neighbours)
    if profile is None:
        return {'per_channel_gain': False, 'gain_range_db': None,
                'pad_db': None, 'mode_channels': None, 'preferred_fs': None}
    ranges = {}
    for mode in profile['max_input_dbu']:
        rng = _soundcard_specs.gain_range(name, mode, neighbours=neighbours)
        if rng is not None:
            ranges[mode] = [float(rng[0]), float(rng[1])]
    pad = profile.get('pad_db')
    restricted = profile.get('mode_channels') or {}
    return {
        'per_channel_gain': _soundcard_specs.per_channel_gain(
            name, neighbours=neighbours),
        'gain_range_db': ranges or None,
        'pad_db': float(pad) if pad else None,
        'mode_channels': ({m: [int(c) for c in ch]
                           for m, ch in restricted.items()} or None),
        'preferred_fs': _soundcard_specs.preferred_fs(
            name, neighbours=neighbours),
    }


def _soundcard_device_caps() -> tuple[list[str], dict[int, dict]]:
    """Per-device soundcard capabilities from ``sounddevice.query_devices``.

    Returns ``(names, caps_by_index)`` where ``names`` is the
    list-of-name shape ``devices.soundcard`` has always carried (kept
    backward-compatible) and ``caps_by_index[i]`` holds
    ``max_input_channels`` / ``max_output_channels`` /
    ``default_samplerate`` / ``candidate_rates`` / ``ao``.  Fully guarded
    — any PortAudio hiccup yields ``([], {})`` so the handshake never
    breaks.
    """
    sd = streams.sd
    if sd is None:
        return [], {}
    try:
        devices = sd.query_devices()
    except Exception:
        return [], {}
    # Full name list up front: profile matching may need to consult
    # SIBLING endpoints (on Windows the model is only identifiable from
    # the WDM-KS twin's name) — see _soundcard_specs.device_profile.
    all_names: list[str] = []
    for d in devices:
        try:
            all_names.append(d['name'])
        except Exception:
            all_names.append('')
    names: list[str] = []
    caps: dict[int, dict] = {}
    for i, d in enumerate(devices):
        try:
            name = d['name']
            max_in = int(d.get('max_input_channels', 0))
            max_out = int(d.get('max_output_channels', 0))
            default_sr = float(d.get('default_samplerate', 0.0) or 0.0)
        except Exception:
            names.append(str(d))
            continue
        names.append(name)
        caps[i] = {
            'driver': 'soundcard', 'index': i, 'name': name,
            'max_input_channels': max_in,
            'max_output_channels': max_out,
            'default_samplerate': default_sr,
            'candidate_rates': _soundcard_candidate_rates(
                sd, i, max_in, default_sr),
            # Rates the hardware itself can run, where knowable. Empty
            # means unknown. Distinct from `candidate_rates`, which also
            # carries the lower rates pydvma delivers by decimating, so
            # the UI can say which is which instead of implying the
            # device runs at 3 kHz.
            'native_rates': [int(r) for r in _soundcard_native_rates(i)],
            # Physical role of each input: 'analogue' or 'loopback'.
            # Absent when the interface is not characterised. A 2i2
            # reports four inputs but 3/4 are a digital tap of the
            # output mix, and recording those unknowingly gives you the
            # playback, not the structure.
            'channel_roles': _soundcard_specs.channel_roles(
                name, max_in, neighbours=all_names) or [],
            # Input modes and their maximum input level in dBu at minimum
            # gain. Together with a gain the operator states, these turn a
            # normalised reading into volts — the UI previews the result so a
            # mistyped gain is obvious before it scales a whole dataset.
            # Empty when the interface is not characterised.
            'input_modes': _soundcard_specs.input_modes(
                name, neighbours=all_names) or [],
            'max_input_dbu': _soundcard_specs.max_input_dbu(
                name, neighbours=all_names) or {},
            # True for a characterised interface with NO analogue gain
            # (e.g. ESI U24 XL): full scale is a hardware constant, so
            # the UI can show it directly instead of asking for a gain.
            'fixed_gain': _soundcard_specs.fixed_gain(
                name, neighbours=all_names),
            'ao': max_out > 0,
        }
        caps[i].update(_gain_model_caps(name, all_names))

    # Backend grouping (Windows lists one interface once per host API,
    # and the entries are NOT equivalent) plus the calibration status —
    # is this device's voltage scale KNOWN, or is VmaxSC=1.0 standing in
    # for a measurement nobody has made? Both are additive; a client
    # that ignores them behaves exactly as before. Probe-free, so the
    # handshake does not get slower.
    from . import devices as _devices
    # Rank INPUTS against inputs and OUTPUTS against outputs. Grouping
    # both directions at once lets a device's output entry out-rank its
    # input entry and take the recommendation, which on this bench left
    # the U24 XL's S/PDIF INPUT unrecommended in favour of a playback
    # endpoint that cannot record at all.
    by_input = _devices.backend_map(kind='input')
    by_output = _devices.backend_map(kind='output')
    for i, c in caps.items():
        inbound = c['max_input_channels'] > 0
        g = (by_input if inbound else by_output).get(i) or {}
        status, volts, advice = _devices.calibration_status(
            c['name'], neighbours=all_names)
        c['hostapi'] = g.get('hostapi')
        c['device_group'] = g.get('group')
        c['recommended'] = bool(g.get('recommended'))
        c['recommended_output'] = bool((by_output.get(i) or {}).get('recommended'))
        c['backend_count'] = int(g.get('siblings') or 1)
        c['is_alias'] = bool(g.get('is_alias'))
        c['is_auxiliary'] = bool(g.get('is_auxiliary'))
        c['calibration_status'] = status
        c['calibration_advice'] = advice
        c['full_scale_volts'] = volts
        c['hostapi_note'] = _devices.HOSTAPI_NOTE.get(g.get('hostapi'))
    return names, caps


def _input_scale_fields(settings) -> dict[str, Any]:
    """The full-scale reference for the live stream, for a ``configured`` reply.

    The samples the bridge ships are in the driver's own units, and what
    counts as *full scale* differs by driver: an NI AI task returns VOLTS
    over the configured ``±VmaxNI`` range, a soundcard returns normalised
    samples scaled by ``VmaxSC`` (volts when the jack has been calibrated,
    a bare 0–1 fraction when it has not).  A client that assumes 1.0 means
    full scale therefore reads a perfectly healthy 3 V signal on a ±5 V NI
    rail as hard clipping — which is what the lab saw on a USB NI card.

    Returns the two additive fields:

    * ``inputVmax`` — ``settings.input_vmax()``, the sample value at full
      scale in whatever units the stream carries.
    * ``inputVmaxIsVolts`` — whether those units are volts (always on NI;
      on a soundcard only once ``VmaxSC`` has been moved off its
      uncalibrated default of 1.0).

    With a full scale per channel (an interface with a preamp each) the
    reply also carries ``inputVmaxChannels`` (the rail of each channel)
    and ``inputVmaxIsVoltsChannels`` (whether each is in volts); then
    ``inputVmax`` is the largest rail and ``inputVmaxIsVolts`` is true
    only when every channel is in volts, so an older client stays safe.

    Guarded: a settings object that cannot answer yields ``{}`` rather
    than failing the handshake, and the client keeps its 1.0 default.
    """
    try:
        vmax = float(settings.input_vmax())
    except Exception:
        return {}
    if not np.isfinite(vmax) or vmax <= 0:
        return {}
    try:
        in_volts = [bool(v) for v in settings.channels_in_volts()]
        rails = [float(v) for v in settings.input_vmax_channels()]
    except Exception:
        in_volts, rails = None, None
    try:
        is_ni = settings.device_driver == 'nidaq'
        vmax_sc = np.asarray(getattr(settings, 'VmaxSC', 1.0), dtype=float)
    except Exception:
        return {'inputVmax': vmax}
    out = {
        'inputVmax': vmax,
        'inputVmaxIsVolts': (all(in_volts) if in_volts is not None
                             else bool(is_ni or np.any(vmax_sc != 1.0))),
    }
    if rails is not None:
        out['inputVmaxChannels'] = rails
        out['inputVmaxIsVoltsChannels'] = in_volts
    return out


def _nidaq_device_caps() -> tuple[list[dict], dict[int, dict]]:
    """Per-device NI capabilities, and the enumerated entries with caps
    attached inline.

    Returns ``(entries, caps_by_index)``.  ``entries`` is
    ``_ni_backend.enumerate_devices()`` output with an additive ``caps``
    key merged onto each entry (so the webui can read a device's caps
    straight off the enumerate list); ``caps_by_index[i]`` is the same
    cap object.  Guarded end-to-end — a device that fails to answer a
    capability query yields ``{}`` for that device rather than aborting
    the handshake.  Only called when ``nidaqmx`` is importable.
    """
    try:
        entries = list(_ni_backend.enumerate_devices())
    except Exception:
        return [], {}
    caps_by_index: dict[int, dict] = {}
    for i, e in enumerate(entries):
        try:
            c = _ni_backend.entry_capabilities(e)
        except Exception:
            c = {}
        entry = dict(e)
        entry['caps'] = c
        entries[i] = entry
        caps_by_index[i] = c
    return entries, caps_by_index


def _default_soundcard_devices() -> tuple[dict | None, dict | None]:
    """The OS's default input and output soundcard, or ``(None, None)``.

    Which device the operating system considers default is the one thing
    a raw enumeration cannot tell the UI, and it is what a first-time
    user almost always wants preselected. Read from PortAudio's
    ``sd.default.device`` pair, and reported as
    ``{driver, index, name, hostapi}`` so the client can match it
    against the enumerated list by index AND name (an index alone is a
    position that reorders — see `streams.resolve_device_index`).

    Either half is ``None`` when there is no default to report: no
    ``sounddevice``, no PortAudio host, the sentinel ``-1``, or an index
    that has fallen outside the current enumeration. Only the soundcard
    backend has a notion of a system default at all; NI does not.
    """
    if streams.sd is None:
        return None, None
    try:
        default_pair = streams.sd.default.device
        indices = (default_pair[0], default_pair[1])
    except (AttributeError, TypeError, IndexError):
        return None, None

    try:
        names = streams.enumerated_device_names('soundcard') or []
        hostapis = streams.enumerated_device_hostapis('soundcard') or []
    except Exception:
        return None, None

    def entry(index):
        if index is None:
            return None
        try:
            index = int(index)
        except (TypeError, ValueError):
            return None
        if index < 0 or index >= len(names):
            return None
        return {
            'driver': 'soundcard',
            'index': index,
            'name': names[index],
            'hostapi': hostapis[index] if index < len(hostapis) else None,
        }

    return entry(indices[0]), entry(indices[1])


def _preferred_twin(device: dict | None) -> dict | None:
    """The best-ranked backend entry of the same physical interface.

    ``device`` is a ``{driver, index, name, hostapi}`` record as
    :func:`_default_soundcard_devices` returns. On Windows the OS
    default points at the MME entry of the interface — the backend
    that truncates to 16 bits and resamples silently (see
    ``devices.HOSTAPI_RANK``) — so "record from the default" should
    move onto the recommended twin (WASAPI / WDM-KS) of that same box.
    Probe-free (``devices.backend_map``); returns ``device`` unchanged
    when there is nothing better, and on any failure.
    """
    if not device:
        return device
    try:
        from . import devices as _devices
        by_input = _devices.backend_map(kind='input')
        index = int(device['index'])
        mine = by_input.get(index)
        if not mine:
            return device
        for i, g in sorted(by_input.items()):
            if g.get('group') == mine.get('group') and g.get('recommended'):
                if int(i) == index:
                    return device
                names = streams.enumerated_device_names('soundcard') or []
                return {
                    'driver': 'soundcard',
                    'index': int(i),
                    'name': names[int(i)] if int(i) < len(names) else device.get('name'),
                    'hostapi': g.get('hostapi'),
                }
    except Exception:
        pass
    return device


def _opened_device_name(settings) -> str | None:
    """Name of the sound card a configure is about to open, or None.

    A capture from Setup's Default row arrives with no ``device_name``
    (the app does not know which device the default is), and neither does
    one configured by index alone. Stamping the enumerated name records
    which interface the server actually opened: python's replay uses it to
    re-find the device (`streams.resolve_device_index`), and the web app
    files a carried calibration under it, so without it a calibration
    carried for that interface never reached a Default-row capture.

    Args:
        settings (MySettings): The configure's settings, driver 'soundcard'.

    Returns the name at ``settings.device_index`` in the sound-card
    enumeration, else the default input's name, else None.
    """
    index = getattr(settings, 'device_index', None)
    if index is not None:
        names = streams.enumerated_device_names('soundcard') or []
        if 0 <= int(index) < len(names) and names[int(index)]:
            return names[int(index)]
    return streams.soundcard_device_name(settings)


def resolve_default_device(default_driver: str) -> tuple[str, int | None, str | None]:
    """What a ``configure`` that names no device should record from.

    Returns ``(driver, index, note)``. For an explicit
    ``default_driver`` (``'mock'``, ``'soundcard'``, ``'nidaq'``) this
    is ``(default_driver, None, None)`` — that backend's own default
    device, exactly as before. For ``'auto'`` it is the operating
    system's default INPUT soundcard, moved onto the best-ranked
    backend of that interface (:func:`_preferred_twin`), or the mock
    signal generator when there is no soundcard at all. ``note`` says
    which, for the operator.

    This exists because the two halves of "Default" used to disagree:
    the capability handshake labelled the UI's Default row with the OS
    default input (the Scarlett on the bench), while a configure that
    omitted ``device_driver`` fell back to the server's ``--driver`` —
    ``mock`` for ``dvma.launch()`` with no settings — so the operator
    read "Default — Analogue 1 + 2 (Focusrite …)", pressed Log, and
    got 100/200 Hz mock sines (3C6 lab, 2026-09-04).
    """
    if default_driver != 'auto':
        return default_driver, None, None
    default_input, _ = _default_soundcard_devices()
    if default_input is None:
        return 'mock', None, ('No default input device found, so "Default" '
                              'records from the mock signal generator.')
    chosen = _preferred_twin(default_input) or default_input
    index = int(chosen['index'])
    hostapi = chosen.get('hostapi')
    note = ('"Default" input is %s%s (soundcard device index %d).'
            % (chosen.get('name'), ' via %s' % hostapi if hostapi else '',
               index))
    return 'soundcard', index, note


def build_capabilities() -> dict[str, Any]:
    """Build the ``capabilities`` payload advertised on ``hello``.

    Reports which backends this process can drive (``mock`` always;
    ``soundcard`` when ``sounddevice`` imported; ``nidaq`` when
    ``nidaqmx`` imported), the enumerated devices for each, and **real
    per-device capabilities** — sample-rate ladders, channel counts, and
    a rich ``device_caps`` map (see the module docstring for the exact
    shape).  All lookups are guarded so a half-installed or flaky driver
    never breaks the handshake.
    """
    backends = ['mock']
    devices: dict[str, list] = {'soundcard': [], 'nidaq': []}

    fs_ladders: dict[str, list[int]] = {}
    max_channels: dict[str, dict[str, int]] = {}
    device_caps: dict[str, dict] = {
        # The mock backend has no real device to probe; a stable stub
        # keeps the map uniform (and its AO is always available via
        # `streams.setup_output_mock`).
        'mock:0': {'driver': 'mock', 'index': 0,
                   'name': 'Mock signal generator', 'ao': True},
    }

    if streams.sd is not None:
        backends.append('soundcard')
        sc_names, sc_caps = _soundcard_device_caps()
        if sc_names:
            devices['soundcard'] = sc_names
        for i, c in sc_caps.items():
            did = 'soundcard:%d' % i
            device_caps[did] = c
            fs_ladders[did] = c['candidate_rates']
            max_channels[did] = {'input': c['max_input_channels'],
                                 'output': c['max_output_channels']}

    if streams.ni is not None:
        backends.append('nidaq')
        entries, ni_caps = _nidaq_device_caps()
        devices['nidaq'] = entries
        for i, c in ni_caps.items():
            did = 'nidaq:%d' % i
            e = entries[i]
            device_caps[did] = {
                'driver': 'nidaq', 'index': i, 'name': e.get('name'),
                'product_type': e.get('product_type'),
                'is_chassis': e.get('is_chassis'),
                'ai_channel_count': e.get('ai_channel_count'),
                'ao_channel_count': e.get('ao_channel_count'),
                **c,
                'ao': bool(c.get('ao_supported'))
                or (e.get('ao_channel_count') or 0) > 0,
            }
            fs_ladders[did] = _bounded_standard_rates(
                c.get('ai_min_rate'), c.get('ai_max_rate'))
            max_channels[did] = {'input': int(e.get('ai_channel_count') or 0),
                                 'output': int(e.get('ao_channel_count') or 0)}

    ao = any(bool(c.get('ao')) for c in device_caps.values())
    default_input, default_output = _default_soundcard_devices()

    return {
        'v': PROTOCOL_VERSION,
        'backends': backends,
        'devices': devices,
        # Per-device maps keyed by "<driver>:<index>" (Wave C); were an
        # empty {} / None placeholder in v1's first cut.
        'fs_ladders': fs_ladders,
        'max_channels': max_channels,
        'device_caps': device_caps,
        # Which device the OS considers default — the enumeration alone
        # cannot say, and it is the sensible initial selection. Either
        # may be null.
        'default_input': default_input,
        'default_output': default_output,
        'pretrigger': True,
        'ao': ao,
        # The native /engine websocket (a second route on this same port,
        # see the module docstring's protocol block and engine_host.py) --
        # its own protocol version and the pydvma version answering it, so
        # a client can tell whether the native path is worth trying before
        # ever opening it.
        'engine': {
            'v': engine_host.ENGINE_PROTOCOL_VERSION,
            'pydvma': datastructure.VERSION,
            # Capability-gated (stage 3): this server owns a SessionJournal
            # and answers journal_set/journal_get/journal_discard_recovered
            # on /engine (see engine_host.handle_connection). An old app
            # build that predates the journal simply never sends those ops
            # and ignores this key, so the addition is purely additive.
            'journal': True,
        },
    }


# ---- capture helper (runs in a worker thread) ----

def _capture_to_dvma(settings, test_name, output=None, cancel_event=None):
    """Run a blocking capture and serialise it to ``.dvma`` bytes.

    Executed in a thread-pool worker because ``acquisition.log_data``
    sleeps for ``stored_time`` seconds (or blocks waiting for a
    trigger).  Returns ``(dvma_bytes, n_samples, n_channels)`` where the
    counts come from the captured ``TimeData``.  The container is
    written through :func:`pydvma.container.save_bytes` — straight to
    bytes, in memory, no temp file — the browser owns the "save to
    disk" step (decision #4).

    ``output`` is an optional ``(N, output_channels)`` stimulus waveform
    in volts (built by :func:`acquisition.signal_generator`); it is
    forwarded verbatim to ``log_data(..., output=...)`` so the AO path
    (and ``settings.use_output_as_ch0``) behaves exactly as it does for
    the Qt logger.

    ``cancel_event`` is a :class:`threading.Event` the capture polls as
    it waits.  A worker thread cannot be killed from the event loop, so
    this is the only way a ``cancel`` frame can actually stop a log in
    progress: setting it makes ``log_data`` stop any stimulus and raise
    :class:`acquisition.CaptureCancelled`, which propagates out of here
    to the awaiting task.
    """
    dataset = acquisition.log_data(settings, test_name=test_name, output=output,
                                   cancel_event=cancel_event)
    td = dataset.time_data_list[0]
    n_samples, n_channels = td.time_data.shape

    dvma_bytes = container.save_bytes(dataset)
    return dvma_bytes, int(n_samples), int(n_channels)


# ---- output / stimulus ----

#: Waveform types accepted in a ``log`` ``output`` spec, mapped to
#: ``acquisition.signal_generator``'s ``sig`` argument.  ``white`` is an
#: alias for band-limited uniform noise.
_OUTPUT_TYPE_ALIASES = {
    'sweep': 'sweep', 'gaussian': 'gaussian',
    'uniform': 'uniform', 'white': 'uniform',
}
#: Keys accepted inside a ``log`` ``output`` object; anything else is
#: rejected with a clear error.
_OUTPUT_SPEC_KEYS = frozenset({'type', 'amp', 'f1', 'f2', 'duration'})

#: Keys accepted inside a ``log`` ``output`` object when
#: ``type == 'multisine'`` -- the wire form of a
#: :func:`acquisition.multisine_generator` ``MultisineSpec`` (``amp`` is
#: this whitelist's name for the generator's ``amp_rms``).  Unlike the
#: classic types this spec carries no ``f1``/``f2``/``duration``: the
#: excited band is bins ``k1..k2`` of an ``n_samples``-sample period, and
#: the waveform's duration is derived from
#: ``(t_periods + p_periods) * n_samples`` -- see
#: dev/plans/2026-08-10-schoukens-bla-design.md.
_OUTPUT_SPEC_KEYS_MULTISINE = frozenset({
    'type', 'amp', 'n_samples', 'k1', 'k2', 'p_periods', 't_periods',
    'seed', 'm', 'e', 'n_exc',
})
#: The multisine int-valued spec fields: DERIVED from the keyset above
#: (everything except ``type``, which is a string, and ``amp``, which is
#: a float mapped onto ``amp_rms``) rather than hand-listed, so adding a
#: key in one place cannot leave the two out of step -- the same
#: derive-don't-duplicate rule as ``_SETTINGS_WHITELIST``.
_MULTISINE_INT_KEYS = tuple(sorted(
    _OUTPUT_SPEC_KEYS_MULTISINE - {'type', 'amp'}))


def _coerce_multisine_int(output_spec, key):
    """Validate ``output_spec[key]`` as an integer-valued spec field.

    Accepts a Python ``int`` or a whole-numbered ``float`` (JSON has no
    distinct integer type, so a wire value of ``4.0`` is legitimate);
    rejects ``bool`` (a JSON ``true``/``false`` slipping into a numeric
    field), non-integral floats, and anything else that doesn't parse as
    a number.  **Numeric strings are rejected too** (``'64'`` is an
    error, not 64) -- unlike the classic sweep/gaussian branch, which
    coerces its fields with ``float(...)`` and so accepts them.  The
    multisine spec is machine-generated by the BLA run store, never
    hand-typed, so a string here means a caller bug worth surfacing
    rather than papering over.  Raises ``ValueError`` naming the key and
    the offending value on failure.
    """
    value = output_spec[key]
    if not isinstance(value, bool):
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
    raise ValueError(
        'multisine output key %r must be an integer (got %r)'
        % (key, value))


def _coerce_multisine_amp(output_spec):
    """Validate ``output_spec['amp']`` as a float (the wire name for
    ``amp_rms``); raises ``ValueError`` naming the value on failure.

    Rejects ``bool``, numeric strings (see `_coerce_multisine_int` --
    this branch does not coerce) and, importantly, non-finite values:
    bare JSON has no NaN/Infinity, but a permissive encoder can emit
    them, and the generator's peak guard is a ``>`` comparison that is
    False for NaN -- so a NaN amplitude would sail past every check and
    reach the DAC as a silent all-NaN buffer.
    """
    value = output_spec['amp']
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            "multisine output key 'amp' must be a number (got %r)"
            % (value,))
    if not math.isfinite(value):
        raise ValueError(
            "multisine output key 'amp' must be finite (got %r)"
            % (value,))
    return float(value)


def _build_multisine_output_signal(settings, output_spec):
    """The ``type == 'multisine'`` branch of :func:`_build_output_signal`.

    Validates ``output_spec`` against :data:`_OUTPUT_SPEC_KEYS_MULTISINE`
    (unknown keys, missing required keys, and field types all raise a
    clear ``ValueError`` naming the offending key) then delegates to
    :func:`acquisition.multisine_generator` for the waveform itself --
    bin/period/channel sanity (``k1``/``k2``/``N`` relationships,
    degenerate ``n_exc``/period counts, the output-rail peak guard) is
    NOT duplicated here; that function's own ``ValueError`` propagates
    unchanged.

    There is deliberately no Nyquist check like the classic branch's:
    the multisine has no ``f1``/``f2``, and its only frequency bound is
    the generator's ``k2 <= (N-1)//2``, which IS the output Nyquist for
    a period of ``n_samples`` at ``output_fs``.  The stronger condition
    a BLA run needs -- ``output_fs == fs``, so the excited bins land on
    the same grid the analysis reads -- is a run-level property this
    single-capture builder cannot see; the webui BLA run preflight
    enforces it before the first capture is requested.
    """
    if 'duration' in output_spec:
        raise ValueError(
            "multisine output does not accept 'duration' -- its "
            "duration is derived from the spec (n_samples, p_periods, "
            "t_periods and fs), not supplied directly")
    unknown = set(output_spec) - _OUTPUT_SPEC_KEYS_MULTISINE
    if unknown:
        # Name the branch: the two keysets barely overlap, so "unknown
        # output key 'f1'" alone reads like a typo when the real cause is
        # a classic-type key sent to a multisine spec.
        raise ValueError(
            'unknown output key(s) for multisine spec: %s. Allowed: %s'
            % (', '.join(sorted(map(str, unknown))),
               ', '.join(sorted(_OUTPUT_SPEC_KEYS_MULTISINE))))
    missing = (_OUTPUT_SPEC_KEYS_MULTISINE - {'type'}) - set(output_spec)
    if missing:
        # ALL of them: a half-built spec is usually missing several, and
        # fixing them one round-trip at a time is needless friction.
        raise ValueError(
            'multisine output spec missing required key(s): %s'
            % (', '.join(repr(k) for k in sorted(missing)),))

    spec = {key: _coerce_multisine_int(output_spec, key)
             for key in _MULTISINE_INT_KEYS}
    spec['amp_rms'] = _coerce_multisine_amp(output_spec)

    _t, y = acquisition.multisine_generator(settings, spec)
    return y, True


def _build_output_signal(settings, output_spec):
    """Turn a ``log`` message ``output`` object into a stimulus waveform.

    Returns ``(y, generated)`` where ``y`` is an
    ``(N, output_channels)`` volts array from
    :func:`acquisition.signal_generator` (or, for
    ``type == 'multisine'``, :func:`acquisition.multisine_generator`) --
    or ``None`` when the spec asks for no output -- and ``generated`` is
    True only when a waveform was built.  For the classic types
    (``sweep``/``gaussian``/``uniform``/``white``/``none``) this mirrors
    the Qt logger's ``create_output_signal``: the Nyquist guard rejects
    ``max(f1, f2) > min(fs, output_fs) / 2`` with a clear error, and the
    type/amp/f1/f2/duration fields map onto ``signal_generator``'s
    ``sig`` / ``amplitude`` / ``f`` / ``T``. ``type == 'multisine'``
    (case-insensitive, like the other types) is a completely separate
    keyset/validation path -- see
    :func:`_build_multisine_output_signal` -- for Schoukens BLA
    captures.

    Raises ``ValueError`` on a non-object spec, an unknown key, an
    unknown ``type``, a Nyquist violation, or (multisine) any
    :func:`acquisition.multisine_generator` validation failure.
    """
    if output_spec is None:
        return None, False
    if not isinstance(output_spec, dict):
        raise ValueError('log.output must be an object or null')

    if str(output_spec.get('type')).lower() == 'multisine':
        return _build_multisine_output_signal(settings, output_spec)

    unknown = set(output_spec) - _OUTPUT_SPEC_KEYS
    if unknown:
        raise ValueError(
            'unknown output key(s): %s. Allowed: %s'
            % (', '.join(sorted(map(str, unknown))),
               ', '.join(sorted(_OUTPUT_SPEC_KEYS))))
    raw_type = output_spec.get('type')
    if raw_type is None or str(raw_type).lower() in ('none', ''):
        return None, False
    sig = _OUTPUT_TYPE_ALIASES.get(str(raw_type).lower())
    if sig is None:
        raise ValueError(
            'unknown output type %r; expected one of %s (or none)'
            % (raw_type, ', '.join(sorted(_OUTPUT_TYPE_ALIASES))))

    amp = float(output_spec.get('amp', 0.0))
    f1 = float(output_spec.get('f1', 0.0))
    f2 = float(output_spec.get('f2', 0.0))
    duration = output_spec.get('duration')
    T = float(settings.stored_time) if duration is None else float(duration)

    f_max = max(f1, f2)
    fs_min = min(float(settings.fs), float(settings.output_fs))
    if f_max > fs_min / 2:
        raise ValueError(
            'highest output frequency %g Hz exceeds Nyquist '
            '(min input/output fs %g Hz / 2 = %g Hz)'
            % (f_max, fs_min, fs_min / 2))

    _t, y = acquisition.signal_generator(
        settings, sig=sig, T=T, amplitude=amp, f=[f1, f2],
        selected_channels='all')
    return y, True


# ---- the no-UI fallback page ----

_NO_UI_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>pydvma serve</title></head>
<body style="font-family:system-ui;max-width:40rem;margin:3rem auto;padding:0 1rem">
<h1>pydvma serve is running</h1>
<p>The WebSocket bridge is live at <code>/ws</code>, but no built UI was
found to serve.</p>
<p>To serve the browser app from this process, build it and point
<code>--ui-dir</code> at the output:</p>
<pre>cd webui &amp;&amp; npm install &amp;&amp; npm run build
pydvma-serve --ui-dir webui/dist</pre>
<p>During development you can instead run the Vite dev server
(<code>npm run dev</code>) and connect it to this bridge with
<code>?bridge=ws://{host}:{port}/ws</code>.</p>
</body></html>
"""


#: Matches a session spill filename and captures its port segment (see
#: `BridgeServer.run`, which names the file ``pydvma-session-<port>.dvma``
#: after the real bound port). A name that does not match this exactly —
#: e.g. a hand-renamed backup — is left alone entirely by
#: `_adopt_previous_session`: neither adopted nor pruned.
_SESSION_FILE_RE = re.compile(r'^pydvma-session-(\d+)\.dvma$')

#: Age (seconds) beyond which a non-adopted, non-live session spill file
#: is deleted by `_adopt_previous_session` — see its docstring's pruning
#: policy. One week comfortably outlives any normal recover-or-dismiss
#: cadence while still keeping an always-on lab machine's temp dir from
#: growing one file per restart forever.
_SESSION_PRUNE_AGE_S = 7 * 24 * 60 * 60

#: Timeout for the liveness probe in `_port_is_live` — long enough that a
#: slow loopback stack never gives a false "dead", short enough that a
#: startup scan over several stale candidates stays fast.
_LIVENESS_PROBE_TIMEOUT_S = 0.2


class _QuietMalformedHandshakes(logging.Filter):
    """Report a connection that never sent a valid request at DEBUG.

    websockets logs every failed opening handshake as an ERROR with a
    full traceback. On this loopback server the commonest cause is
    harmless: something connected and hung up without a request (another
    pydvma's liveness probe, a port scanner) or sent a ``HEAD`` (an
    editor's or launcher's health check). In a notebook kernel running
    `pydvma.session.launch` that traceback prints red under whatever
    cell runs next. Only that case — ``InvalidMessage``, "did not
    receive a valid HTTP request" — is downgraded to a one-line DEBUG
    record; any other handshake failure, such as an error in
    :meth:`BridgeServer._process_request`, still logs as an ERROR.
    """

    def filter(self, record):
        exc = record.exc_info[1] if record.exc_info else None
        if exc is not None and record.getMessage() == 'opening handshake failed':
            from websockets.exceptions import InvalidMessage
            if isinstance(exc, InvalidMessage):
                record.levelno, record.levelname = logging.DEBUG, 'DEBUG'
                record.msg = 'opening handshake failed: %s'
                record.args = (exc,)
                record.exc_info = record.exc_text = None
        return True


#: The logger `BridgeServer` hands websockets: its own records propagate
#: as usual, minus the malformed-handshake noise (see
#: `_QuietMalformedHandshakes`).
_WS_LOGGER = logging.getLogger('pydvma.serve.websockets')
_WS_LOGGER.addFilter(_QuietMalformedHandshakes())

#: Seconds :meth:`BridgeServer.apply_settings` waits for each connected
#: tab to answer an ``apply_settings`` push. Applying is a few store
#: writes, so a live tab answers in milliseconds; this bounds the wait
#: on a tab that never will (an app build predating the frame, or a tab
#: frozen in the background).
APPLY_SETTINGS_ANSWER_TIMEOUT_S = 5.0


def _port_is_live(port, host=DEFAULT_HOST):
    """True when something is listening on ``host:port`` right now.

    A short-timeout TCP connect probe. `_adopt_previous_session` uses
    this to recognise a candidate spill file as belonging to a
    STILL-RUNNING ``pydvma-serve`` process (the same port reused across
    a quick restart, or simply two processes at once) rather than one
    genuinely abandoned by a crash — adopting or deleting a live
    process's own spill file out from under it would be a real bug, not
    just an edge case.

    Any probe failure (connection refused — the overwhelmingly common
    case, an unreachable host, an out-of-range port from a corrupt
    filename) is treated as "not live": the caller's candidate then
    goes through the ordinary adopt/prune path instead of being
    protected as someone's live spill.

    Once connected, the probe asks for ``/config`` and reads the start
    of the reply before closing. A bare connect-and-close made a live
    serve's websockets layer log "opening handshake failed" with a
    traceback — in a notebook running two `pydvma.session.launch`
    sessions, a red error in the very kernel that started the first.
    A plain GET is answered like any page request, so nothing is
    logged; whether a reply arrives does not change the verdict, which
    is still just "something accepted the connection".

    Args:
        port: TCP port to probe.
        host: address to probe (loopback in normal use — this module
            never binds anywhere else).
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return False
    try:
        sock.settimeout(_LIVENESS_PROBE_TIMEOUT_S)
        if sock.connect_ex((host, port)) != 0:
            return False
        try:
            sock.sendall(('GET /config HTTP/1.1\r\nHost: %s:%d\r\n'
                          'Connection: close\r\n\r\n' % (host, port))
                         .encode('ascii'))
            sock.recv(64)
        except OSError:
            pass  # connected is the verdict; the reply is only courtesy
        return True
    except (OSError, OverflowError):
        return False
    finally:
        sock.close()


def _adopt_previous_session(journal, directory=None, host=DEFAULT_HOST):
    """Offer the newest READABLE previous-run session file for recovery.

    Scans ``directory`` (default: the system temp dir) for
    ``pydvma-session-<port>.dvma`` spill files left by earlier serve
    processes (see `BridgeServer.run`, which names the file after the
    real bound port). Each candidate is classified before anything else
    happens to it:

    - a filename whose port segment does not parse as an integer (see
      :data:`_SESSION_FILE_RE`) is left ALONE entirely — it may not
      even be a pydvma spill file (e.g. a user's manual rename);
    - a candidate whose port answers a live TCP connect right now (see
      `_port_is_live`) is presumed to belong to a STILL-RUNNING serve
      process, so it too is left alone entirely — never adopted, never
      pruned. This is an ACCEPTED trade-off, not an oversight: an
      unrelated process that happens to be listening on that same port
      right now (a different app, a stale non-pydvma service) makes a
      genuinely dead spill file look live and get skipped. The cost is
      a missed recovery offer / a delayed prune, never a wrong adopt or
      a wrong delete, which is the direction that actually matters.

    Adoption then walks the remaining candidates NEWEST-to-OLDEST (by
    mtime) and adopts the first one that is actually good: it must
    start with the zip magic ``b'PK'`` (a stray non-``.dvma`` file must
    never be offered to a user as a session) AND actually read back via
    :meth:`pydvma.journal.SessionJournal.adopt_recovered`, whose return
    value says whether it did (a corrupt, truncated, or since-deleted
    file is a no-op there). A candidate that fails either check is
    skipped in favour of the next-newest one, rather than suppressing
    recovery entirely just because the single newest file happened to
    be bad.

    Pruning runs last: every non-live, parseable-port candidate that
    was NOT the one adopted, and whose mtime is older than
    :data:`_SESSION_PRUNE_AGE_S` (7 days), is deleted (best-effort —
    this is what keeps an always-on lab machine's temp dir from
    accumulating one spill file per ``pydvma-serve`` restart forever).
    A candidate inside that window is left in place even when it was
    not the one offered, so a human can still find it by hand.

    The app offers "Recover session from a previous run?" for whatever
    was adopted; the file itself is deleted only when the user
    dismisses the offer (:meth:`pydvma.journal.SessionJournal.
    discard_recovered`).

    Args:
        journal: the :class:`pydvma.journal.SessionJournal` to adopt
            the recovered bytes into.
        directory: directory to scan, or ``None`` for the system temp
            dir (``tempfile.gettempdir()``) — the real default in
            normal use; ``BridgeServer`` instead passes its own
            :attr:`~BridgeServer.session_dir`, and tests point that at
            a scratch directory so a scan never touches (or adopts
            from) a real user's temp dir.
        host: address the liveness probe (:func:`_port_is_live`) dials.
            ``BridgeServer`` passes its own :attr:`~BridgeServer.host`
            — a ``--host``-bound serve's live spill must be probed on
            the SAME address it is actually listening on, or a still-
            running process there would be misjudged dead.

    Returns:
        The :class:`pathlib.Path` of the adopted file, or ``None`` if
        nothing was adopted.
    """
    root = Path(directory) if directory is not None else Path(tempfile.gettempdir())
    try:
        paths = list(root.glob('pydvma-session-*.dvma'))
    except OSError:
        return None

    # Only a parseable, currently-dead-port candidate is ever adopted or
    # pruned -- see the docstring.
    eligible = []
    for p in paths:
        m = _SESSION_FILE_RE.match(p.name)
        if not m:
            continue
        if _port_is_live(int(m.group(1)), host=host):
            continue
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        eligible.append((p, mtime))
    eligible.sort(key=lambda item: item[1], reverse=True)  # newest first

    adopted = None
    for p, _mtime in eligible:
        try:
            with open(p, 'rb') as fh:
                magic = fh.read(2)
        except OSError:
            continue
        if magic != b'PK':
            continue
        if journal.adopt_recovered(p):
            adopted = p
            break

    cutoff = time.time() - _SESSION_PRUNE_AGE_S
    for p, mtime in eligible:
        if p == adopted or mtime >= cutoff:
            continue
        try:
            p.unlink()
        except OSError:
            pass

    return adopted


# ---- the server ----

class BridgeServer:
    """The ``pydvma serve`` WebSocket + static-file server.

    One instance owns the whole process: the loopback listener, the
    ``/config`` document, static UI serving, and one control WebSocket
    per connected browser tab.  Construct it, then ``await run()``.

    Args:
        host: bind address (loopback only in normal use).
        port: TCP port.
        ui_dir: directory of the built UI to serve, or ``None`` to serve
            only the WebSocket + a helpful 404 page.
        settings_json: dict returned verbatim from ``GET /config`` (the
            UI's launch document); ``{}`` when no ``--settings`` given.
        default_driver: ``device_driver`` injected into ``configure``
            messages that omit one (from ``--driver``); ``'auto'``
            resolves per :func:`resolve_default_device`.
        session_dir: directory :attr:`journal`'s spill file lives in
            and :func:`_adopt_previous_session` scans, or ``None`` for
            the system temp dir (``tempfile.gettempdir()``) — the real
            default in normal use. Tests pass a scratch directory so a
            test run's spill files never land in (or get adopted from)
            a real user's temp dir.
        recover: whether ``__init__`` offers a previous-run spill file
            for recovery at all (default ``True``). ``False`` skips
            the startup scan entirely — for tests that construct many
            short-lived servers against a shared ``session_dir`` and
            don't want one run adopting another's leftovers.
        save_dir: the app's starting WORKING FOLDER — where Save and Load
            open, see :mod:`pydvma.savefolder` — or ``None`` for the
            current working directory (for `pydvma.launch`, the
            notebook's folder). Must exist.

    Attributes:
        journal: this process's :class:`pydvma.journal.SessionJournal`
            — the authoritative session document plus any captures
            registered since the last document post (stage 3 of the
            native-engine arc). Shared by every ``/engine`` connection
            (``_handler`` passes it into
            :func:`engine_host.handle_connection`) and by the bridge's
            ``log`` path (:meth:`_Connection._on_log` registers each
            capture at birth).
        session_dir: resolved from the ``session_dir`` constructor
            argument (see above) — where the spill file is written
            (:meth:`run`) and where recovery is scanned from
            (:func:`_adopt_previous_session`).
        save_folder: the :class:`pydvma.savefolder.SaveFolder` holding the
            app's working folder, shared by every ``/engine`` connection.
        recovered_session_path: the :class:`pathlib.Path` adopted for
            recovery at startup, or ``None`` — the return value of
            :func:`_adopt_previous_session`, kept so callers (``main``)
            can report which file the offer refers to.
    """

    def __init__(self, *, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
                 ui_dir: Path | None = None, settings_json: dict | None = None,
                 default_driver: str = 'mock',
                 session_dir: Path | str | None = None, recover: bool = True,
                 save_dir: Path | str | None = None):
        self.host = host
        self.port = port
        self.ui_dir = ui_dir
        self.settings_json = settings_json or {}
        self.default_driver = default_driver
        self._server = None
        self.session_dir = (Path(session_dir) if session_dir is not None
                            else Path(tempfile.gettempdir()))
        self.journal = journal_mod.SessionJournal()
        self.save_folder = savefolder_mod.SaveFolder(save_dir)
        # One `_Connection` per open app tab (its /ws socket), for
        # `apply_settings` to reach them all. Touched only on the loop.
        self._connections = set()
        self._apply_seq = 0
        self.recovered_session_path = None
        if recover:
            self.recovered_session_path = _adopt_previous_session(
                self.journal, directory=self.session_dir, host=self.host)

    # -- HTTP (static + /config) --

    def _http_response(self, status: int, content_type: str, body: bytes,
                       reason: str = 'OK'):
        from websockets.http11 import Response
        from websockets.datastructures import Headers
        headers = Headers()
        headers['Content-Type'] = content_type
        headers['Content-Length'] = str(len(body))
        return Response(status, reason, headers, body)

    def _serve_static(self, path: str):
        """Serve a file from ``ui_dir`` for a plain GET request.

        Maps ``/`` to ``index.html``, guards against path traversal
        outside ``ui_dir``, and falls back to ``index.html`` for
        extension-less unknown routes (SPA behaviour).  Returns the
        no-UI 404 page when ``ui_dir`` is unset or missing.
        """
        if self.ui_dir is None or not self.ui_dir.exists():
            body = _NO_UI_HTML.format(host=self.host, port=self.port).encode('utf-8')
            return self._http_response(404, 'text/html; charset=utf-8', body,
                                       reason='Not Found')
        root = self.ui_dir.resolve()
        rel = path.lstrip('/') or 'index.html'
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return self._http_response(403, 'text/plain; charset=utf-8',
                                       b'Forbidden', reason='Forbidden')
        if not target.is_file():
            # SPA fallback: extension-less routes → index.html.
            last = rel.rsplit('/', 1)[-1]
            index = root / 'index.html'
            if '.' not in last and index.is_file():
                target = index
            else:
                return self._http_response(404, 'text/plain; charset=utf-8',
                                           b'Not Found', reason='Not Found')
        ctype, _ = mimetypes.guess_type(str(target))
        body = target.read_bytes()
        return self._http_response(200, ctype or 'application/octet-stream', body)

    def _process_request(self, connection, request):
        """``websockets`` process_request hook.

        Returns ``None`` for ``/ws`` or ``/engine`` (let the WebSocket
        handshake proceed), a JSON ``Response`` for ``/config``, or a
        static-file ``Response`` for anything else. An ``/engine``
        connection gets its own inbound ceiling here,
        `ENGINE_MAX_MESSAGE_BYTES`, in place of the server-wide
        `WS_MAX_MESSAGE_BYTES` that ``/ws`` keeps.
        """
        path = request.path.split('?', 1)[0]
        if path == '/ws':
            return None  # proceed with the WebSocket upgrade
        if path == '/engine':
            # Native engine ops: whole-capture and whole-document frames.
            _set_inbound_cap(connection, ENGINE_MAX_MESSAGE_BYTES)
            return None  # proceed with the WebSocket upgrade
        if path == '/config':
            body = json.dumps(self.settings_json).encode('utf-8')
            return self._http_response(200, 'application/json; charset=utf-8', body)
        return self._serve_static(path)

    # -- WebSocket control channel --

    async def _handler(self, websocket):
        """Per-connection entry point: dispatch control messages.

        Branches FIRST on the upgrade path: ``/engine`` is the native
        engine-ops websocket (:func:`engine_host.handle_connection`, its
        own binary-frame protocol — see that module's docstring), and
        everything else (``/ws``) is the acquisition bridge protocol
        documented at the top of this module. Creates a fresh
        :class:`_Connection` for the bridge path (its own stream id, seq,
        and monitor task) and drives it until the socket closes, then
        tears the monitor down. Both branches share :attr:`journal` —
        stage 3 of the native-engine arc.
        """
        path = websocket.request.path.split('?', 1)[0]
        if path == '/engine':
            await engine_host.handle_connection(
                websocket, journal=self.journal, save_folder=self.save_folder)
            return
        conn = _Connection(websocket, journal=self.journal)
        self._connections.add(conn)
        try:
            async for raw in websocket:
                if isinstance(raw, (bytes, bytearray)):
                    # v1 clients never send binary control frames.
                    continue
                await conn.dispatch(raw, self)
        finally:
            self._connections.discard(conn)
            await conn.close()

    async def apply_settings(self, doc, default_driver=None,
                             answer_timeout=APPLY_SETTINGS_ANSWER_TIMEOUT_S):
        """Push a settings document to every open app tab.

        The server half of `pydvma.session.Session.apply_settings`;
        must run on this server's event loop. Refuses outright, sending
        nothing and changing nothing, while any tab's capture is in
        flight (logging, or armed and waiting for its trigger: a
        settings change then could not apply to that capture, and
        reopening the stream under it would wreck it). Otherwise sends
        each tab an ``apply_settings`` frame and gathers the answers
        concurrently, giving each up to ``answer_timeout`` seconds.

        Unless every tab that answered refused, ``doc`` then replaces
        :attr:`settings_json` (served at ``/config``), so a tab opened
        or reloaded later starts from it — including when no tab is
        open at all — and ``default_driver``, when given, replaces
        :attr:`default_driver`, as if the server had been started with
        these settings.

        Args:
            doc (dict): the complete ``/config`` document to apply.
            default_driver (str or None): the acquisition driver a
                ``configure`` naming no device falls back to, or None to
                keep the current one.
            answer_timeout (float): seconds to wait for each tab.

        Returns:
            result (dict): ``busy`` (True when refused for a capture in
                flight), ``tabs`` (how many tabs were open), ``applied``
                (how many applied it), ``refused`` (each refusing tab's
                reason), ``silent`` (tabs that did not answer, or closed
                before they could), ``notes`` (what applying tabs
                reported, e.g. a device they do not list), and
                ``changed`` (whether ``/config`` was replaced).
        """
        conns = list(self._connections)
        result = {'busy': False, 'tabs': len(conns), 'applied': 0,
                  'refused': [], 'silent': 0, 'notes': [], 'changed': False}
        if any(c.capture_in_flight for c in conns):
            result['busy'] = True
            return result
        self._apply_seq += 1
        answers = await asyncio.gather(*(
            c.offer_settings(self._apply_seq, doc, answer_timeout)
            for c in conns))
        for answer in answers:
            if answer['outcome'] == 'applied':
                result['applied'] += 1
                result['notes'].extend(answer.get('notes', []))
            elif answer['outcome'] == 'refused':
                result['refused'].append(answer['reason'])
            else:
                result['silent'] += 1
        if result['applied'] or not result['refused']:
            self.settings_json = dict(doc)
            if default_driver is not None:
                self.default_driver = default_driver
            result['changed'] = True
        return result

    async def run(self):
        """Start listening and serve forever (until cancelled).

        Binds ``host:port`` (use port 0 for an ephemeral port; read it
        back from :attr:`sockets`) and blocks in the server's
        ``serve_forever`` loop.  Also points :attr:`journal`'s spill
        file at ``<session_dir>/pydvma-session-<port>.dvma`` for the
        REAL bound port — only known once the listener is up, so this
        cannot happen in ``__init__`` when ``port=0``.
        """
        from websockets.asyncio.server import serve
        async with serve(
            self._handler, self.host, self.port,
            process_request=self._process_request,
            # The server-wide inbound ceiling is /ws's; /engine raises its
            # own per connection in `_process_request` (see
            # WS_MAX_MESSAGE_BYTES / ENGINE_MAX_MESSAGE_BYTES).
            max_size=WS_MAX_MESSAGE_BYTES,
            # No permessage-deflate. A browser offers it, and websockets
            # then deflates every outbound frame and inflates every inbound
            # one ON THIS EVENT LOOP: 4.6 s for a 200 MB frame against
            # 0.1 s plain (measured 2026-11-06), during which the live
            # scope, /ws and every other /engine connection stall -- for a
            # few percent on float data and zip containers. Loopback has
            # the bandwidth.
            compression=None,
            logger=_WS_LOGGER,
        ) as server:
            self._server = server
            port = server.sockets[0].getsockname()[1]
            self.journal.set_spill_path(
                self.session_dir / ('pydvma-session-%d.dvma' % port))
            await server.serve_forever()

    @property
    def sockets(self):
        """The listening sockets (available after :meth:`run` binds)."""
        return getattr(self._server, 'sockets', None)


class _Connection:
    """State for one browser tab: stream id, seq, and monitor task.

    Kept per-connection (not on :class:`BridgeServer`) so two tabs get
    independent sequence numbers and monitor loops.  The underlying
    ``streams.REC`` recorder is process-global, so concurrent tabs share
    one hardware stream — acceptable for the single-user lab stance.
    """

    _next_stream_id = 0

    def __init__(self, websocket, journal=None):
        self.ws = websocket
        # Captures register here at birth — stage 3.
        self._journal = journal
        _Connection._next_stream_id = (_Connection._next_stream_id + 1) & 0xFFFF
        self.stream_id = _Connection._next_stream_id or 1
        self.seq = 0
        self.settings = None  # last configured MySettings
        # What the LIVE stream was actually opened with. Usually
        # `self.settings` itself; a separate object when the host API
        # refused the requested rate and the monitor had to step up to a
        # runnable one (see `_open_live_stream`). Captures still target
        # `self.settings`.
        self._stream_settings = None
        self._monitor_task: asyncio.Task | None = None
        self._monitor_stop = asyncio.Event()
        # The in-flight `log`, dispatched as its own task so the receive
        # loop keeps reading (a `cancel` sent during a capture has to be
        # READ during the capture to be worth anything), plus the
        # threading.Event the worker polls to stop cooperatively.
        self._log_task: asyncio.Task | None = None
        self._log_cancel: threading.Event | None = None
        # `apply_settings` pushes awaiting this tab's answer, by id.
        self._settings_waiters: dict[int, asyncio.Future] = {}

    @property
    def capture_in_flight(self) -> bool:
        """True while this tab's ``log`` is running, armed or not."""
        return self._log_task is not None and not self._log_task.done()

    async def offer_settings(self, apply_id: int, doc: dict,
                             timeout: float) -> dict:
        """Send one ``apply_settings`` push and wait for the answer.

        Returns ``{'outcome': 'applied', 'notes': [...]}``,
        ``{'outcome': 'refused', 'reason': str}``, ``{'outcome':
        'silent'}`` when no answer came within ``timeout`` seconds, or
        ``{'outcome': 'gone'}`` when the socket closed first. Never
        raises: one bad tab must not sink the push to the others.
        """
        fut = asyncio.get_running_loop().create_future()
        self._settings_waiters[apply_id] = fut
        try:
            await self._send_json({'type': 'apply_settings', 'id': apply_id,
                                   'settings': doc, 'source': 'notebook'})
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return {'outcome': 'silent'}
        except Exception:
            return {'outcome': 'gone'}
        finally:
            self._settings_waiters.pop(apply_id, None)

    def _on_settings_applied(self, msg: dict) -> None:
        """Settle the waiting `offer_settings` with the tab's answer."""
        fut = self._settings_waiters.get(msg.get('id'))
        if fut is None or fut.done():
            return  # late (timed out) or unknown: nothing waits on it
        if msg.get('ok') is True:
            notes = msg.get('notes')
            notes = [str(n) for n in notes] if isinstance(notes, list) else []
            fut.set_result({'outcome': 'applied', 'notes': notes})
        else:
            fut.set_result({'outcome': 'refused',
                            'reason': str(msg.get('reason') or 'refused')})

    # -- helpers --

    async def _send_json(self, obj: dict) -> None:
        await self.ws.send(json.dumps(obj))

    async def _send_error(self, message: str) -> None:
        await self._send_json({'type': 'error', 'message': message})

    async def _send_warning(self, message: str) -> None:
        # A notice, never an error: the client fails whatever request is
        # waiting on an `error` frame, which used to reject the very capture
        # a data-integrity notice described.
        await self._send_json({'type': 'warning', 'message': message})

    def _next_seq(self) -> int:
        seq = self.seq
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        return seq

    # -- dispatch --

    async def dispatch(self, raw: str, server: BridgeServer) -> None:
        """Parse and route one JSON control message.

        Every type is handled inline (so replies keep their request
        order) except ``log``, which is spawned as a background task:
        a capture blocks for ``stored_time`` seconds or longer, and
        awaiting it here would stop the connection reading the very
        ``cancel`` frame meant to interrupt it.
        """
        try:
            msg = json.loads(raw)
        except (ValueError, TypeError):
            await self._send_error('invalid JSON control frame')
            return
        if not isinstance(msg, dict):
            await self._send_error('control frame must be a JSON object')
            return
        mtype = msg.get('type')
        try:
            if mtype == 'hello':
                await self._on_hello(server)
            elif mtype == 'configure':
                await self._on_configure(msg, server)
            elif mtype == 'start_monitor':
                await self._on_start_monitor()
            elif mtype == 'stop_monitor':
                await self._on_stop_monitor()
            elif mtype == 'log':
                await self._start_log(msg)
            elif mtype == 'cancel':
                await self._on_cancel()
            elif mtype == 'settings_applied':
                self._on_settings_applied(msg)
            else:
                await self._send_error('unknown message type %r' % (mtype,))
        except Exception as exc:  # never let one bad request kill the socket
            await self._send_error('%s: %s' % (type(exc).__name__, exc))

    async def _on_hello(self, server: BridgeServer) -> None:
        cap = build_capabilities()
        # What a configure naming no device records from (see
        # `resolve_default_device`): the app resolves its Default row
        # through `default_input` only under 'auto'.
        cap['default_driver'] = server.default_driver
        cap['type'] = 'capabilities'
        await self._send_json(cap)

    @staticmethod
    def _reresolve_device_index(driver, index, expected_name):
        """Re-point a stale ``device_index`` at the device the client meant.

        Device indices are POSITIONS in an enumeration, not identities.
        PortAudio renumbers whenever the device list changes — observed
        live on 2026-08-10, a Scarlett 2i2 sat at index 2 and then at
        index 1 an hour later once another interface left the list. The
        UI enumerates once when it connects, so any change between then
        and a capture silently points the log at a different device: the
        wrong signal, recorded under the right name, with no error.

        The client therefore sends the NAME it believed it was selecting
        alongside the index, and this checks the two still agree. Returns
        ``(index, note_or_None)``:

        - names agree, or nothing to check → the index unchanged;
        - the name is now at a different index → THAT index, plus a note
          (the user picked a device, not a number);
        - the name is gone entirely → raises ``ValueError``, because
          continuing would record silence or the wrong instrument.

        A duplicated name is left alone: two identical interfaces make
        the index the only thing distinguishing them, so second-guessing
        it would be a downgrade.

        Thin delegation to :func:`streams.resolve_device_index`, which
        is where the logic now lives so that the Python API and
        ``--settings`` paths get the same protection this bridge has
        had since 2026-08-10.
        """
        return streams.resolve_device_index(driver, index, expected_name)

    async def _on_configure(self, msg: dict, server: BridgeServer) -> None:
        raw_settings = msg.get('settings') or {}
        if not isinstance(raw_settings, dict):
            await self._send_error('configure.settings must be an object')
            return
        unknown = set(raw_settings) - _SETTINGS_WHITELIST
        if unknown:
            await self._send_error(
                'unknown setting(s): %s. Allowed keys: %s'
                % (', '.join(sorted(unknown)), ', '.join(sorted(_SETTINGS_WHITELIST)))
            )
            return

        kwargs = dict(raw_settings)
        # No device named: record from what "Default" means on this
        # server — the OS default input soundcard under ``--driver
        # auto`` (the device the UI's Default row is labelled with),
        # else the configured backend's own default. See
        # `resolve_default_device` for the lab bug this closes.
        default_note = None
        if kwargs.get('device_driver') is None:
            drv, default_index, default_note = resolve_default_device(
                server.default_driver)
            kwargs['device_driver'] = drv
            if default_index is not None and kwargs.get('device_index') is None:
                kwargs['device_index'] = default_index
        driver = kwargs['device_driver']
        # Guard driver availability with a clear message before MySettings
        # (which would otherwise probe hardware / raise late).
        if driver == 'soundcard' and streams.sd is None:
            await self._send_error(
                "device_driver='soundcard' needs the [soundcard] extra "
                "(pip install pydvma[soundcard]); sounddevice is not available.")
            return
        if driver == 'nidaq' and streams.ni is None:
            await self._send_error(
                "device_driver='nidaq' needs the [ni] extra "
                "(pip install pydvma[ni]); nidaqmx is not available.")
            return

        # A device index is a position in an enumeration, not an identity.
        # If the client told us which device it believed it was picking,
        # make sure the index still points at it.
        device_note = None
        expected_name = msg.get('device_name')
        if expected_name is not None and not isinstance(expected_name, str):
            await self._send_error('configure.device_name must be a string')
            return
        try:
            kwargs['device_index'], device_note = self._reresolve_device_index(
                driver, kwargs.get('device_index'), expected_name)
        except ValueError as exc:
            await self._send_error(str(exc))
            return
        if device_note:
            print(device_note)

        settings = options.MySettings(**kwargs)
        if settings.device_driver == 'soundcard' and not settings.device_name:
            settings.device_name = _opened_device_name(settings)
        self._stream_settings, rate_note = self._open_live_stream(settings)
        if self._stream_settings is settings and streams.REC is not None:
            self.settings = streams.REC.settings
        else:
            # The monitor had to step up; captures still target what the
            # user asked for.
            self.settings = settings

        rec = streams.REC
        osc_samples = int(rec.osc_time_data.shape[0]) if rec is not None else 0
        payload = {
            'type': 'status',
            'event': 'configured',
            'streamId': self.stream_id,
            'driver': self.settings.device_driver,
            'fs': self._stream_fs(rec),
            'channels': int(self.settings.channels),
            'chunkSize': int(self.settings.chunk_size),
            'oscSamples': osc_samples,
            **_input_scale_fields(self.settings),
        }
        # Additive: present only when there is something the user could
        # not otherwise know — the index had to be re-pointed, the
        # monitor had to step up to a runnable rate, or the device clock
        # could not be put where it was asked to go.
        notes = [n for n in (default_note, device_note, rate_note,
                             getattr(rec, 'clock_note', None),
                             getattr(rec, 'wedge_note', None)) if n]
        if notes:
            payload['deviceNote'] = ' '.join(notes)
        await self._send_json(payload)

    def _open_live_stream(self, settings):
        """Open the monitor stream, stepping the rate up if it is refused.

        Returns ``(opened_settings, note)`` — the settings object the
        stream is actually running on (``settings`` itself in the normal
        case) and a message for the operator, or ``None``.

        pydvma offers target rates the hardware cannot run (3 kHz on a
        44.1 kHz-floor card, 500 Hz on the ESI U24 XL's 8 kHz floor):
        ``log_data`` delivers them by capturing at a native rate and
        decimating.  The LIVE stream has no such escape, and whether it
        opens at all is a host-API lottery — CoreAudio resamples for
        some devices and PortAudio refuses outright for others
        (``Invalid sample rate``, PaErrorCode -9997, measured on
        BlackHole 2ch at 500 Hz).  Letting that refusal fail the whole
        ``configure`` would take the target off the table entirely,
        including for the logs that CAN deliver it.

        So on a rate refusal the monitor is reopened at the rate
        ``streams.select_capture_fs`` would capture at, with chunk
        geometry scaled to keep the same time window
        (``acquisition._capture_settings``).  The oscilloscope then runs
        honestly at a rate the device supports — reported as such in
        ``status/configured.fs`` — while captures continue to target
        ``settings.fs``.  Any other failure is left to propagate.
        """
        try:
            streams.start_stream(settings)
            return settings, None
        except Exception as exc:
            if not _is_unsupported_rate_error(exc):
                raise
            step, reason = streams.select_capture_fs(settings)
            if reason == 'unknown' or float(step) <= float(settings.fs):
                raise
            monitor = acquisition._capture_settings(settings, float(step))
            streams.start_stream(monitor)
            note = ('%g Hz is not a rate this device can run, so the live '
                    'monitor runs at %g Hz; logged captures are still '
                    'delivered at %g Hz (captured high and decimated).'
                    % (float(settings.fs), float(step), float(settings.fs)))
            print(note)
            return monitor, note

    def _stream_fs(self, rec) -> float:
        """The rate the live stream really delivers, in Hz.

        ``settings.fs`` is what was ASKED for.  The two can differ, and
        the client draws frequency axes from this number, so report the
        truth where the backend knows it:

        - ``streams.Recorder.stream_fs`` is PortAudio's own answer for
          the open stream, and wins whenever it is known;
        - otherwise the recorder's ``settings.fs`` — the rate the stream
          was opened WITH, which differs from the request when the NI
          recorder adopted a DAQmx-coerced rate (a 9234 snaps 5000 →
          5120) or when :meth:`_open_live_stream` had to step the
          monitor up to a runnable rate;
        - failing both, the request stands.

        A device whose CLOCK is parked elsewhere is a different fault and
        is not reported here: the OS resamples into the requested rate,
        so the delivered rate — and the axis — stay correct while the
        quality does not.  That one travels as ``deviceNote``
        (``streams.Recorder.clock_note``).
        """
        fs = float(self.settings.fs)
        if rec is None:
            return fs
        live = None
        for candidate in (getattr(rec, 'stream_fs', None),
                          getattr(getattr(rec, 'settings', None), 'fs', None)):
            try:
                candidate = float(candidate) if candidate else None
            except (TypeError, ValueError):
                candidate = None
            if candidate:
                live = candidate
                break
        if live and abs(live - fs) > 1e-6:
            return live
        return fs

    async def _on_start_monitor(self) -> None:
        if streams.REC is None:
            await self._send_error('start_monitor requires configure first')
            return
        if self._monitor_task is not None and not self._monitor_task.done():
            await self._send_json({'type': 'status', 'event': 'monitoring',
                                   'streamId': self.stream_id})
            return
        self._monitor_stop = asyncio.Event()
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        await self._send_json({'type': 'status', 'event': 'monitoring',
                               'streamId': self.stream_id})

    async def _on_stop_monitor(self) -> None:
        await self._stop_monitor()
        await self._send_json({'type': 'status', 'event': 'monitor_stopped',
                               'streamId': self.stream_id})

    async def _stop_monitor(self) -> None:
        self._monitor_stop.set()
        task, self._monitor_task = self._monitor_task, None
        if task is not None:
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _monitor_loop(self) -> None:
        """Ship incremental oscilloscope chunks at ~:data:`MONITOR_HZ`.

        Each tick reads the recorder's current ``osc_time_data`` window,
        asks the :class:`_MonitorCursor` how many samples are new, and
        sends that many from the tail as a ``msgType=1`` frame.  See the
        module docstring for the incremental scheme.
        """
        loop = asyncio.get_running_loop()
        tick = 1.0 / MONITOR_HZ
        cursor: _MonitorCursor | None = None
        seen_last: int | None = None      # counting recorders (hardware)
        quiet_since: float | None = None  # when new samples last stopped
        stall_reported = False
        try:
            while not self._monitor_stop.is_set():
                rec = streams.REC
                if rec is None:
                    await asyncio.sleep(tick)
                    continue
                osc, seen = _osc_snapshot(rec)
                buffer_len = osc.shape[0]
                n_channels = osc.shape[1] if osc.ndim == 2 else 1
                fs = float(rec.settings.fs)
                now = loop.time()

                if (cursor is None or cursor.fs != fs
                        or cursor.buffer_len != buffer_len):
                    # (Re)bind to this recorder geometry: the wall-clock
                    # cursor for the mock, the delivered count for the
                    # rest. A reconfigure mid-monitor lands here too.
                    cursor = _MonitorCursor(fs, buffer_len)
                    cursor.start(now)
                    seen_last = seen
                    quiet_since = None
                    stall_reported = False
                    await asyncio.sleep(tick)
                    continue

                if seen is not None and seen_last is not None:
                    n_new = min(max(int(seen - seen_last), 0), buffer_len)
                    seen_last = seen
                elif seen is not None:
                    seen_last = seen
                    n_new = 0
                else:
                    n_new, _overrun = cursor.take(now)
                if n_new > 0:
                    payload = osc[buffer_len - n_new:, :]
                    frame = encode_chunk(self.stream_id, self._next_seq(), payload, fs)
                    await self.ws.send(frame)
                    quiet_since = None
                    stall_reported = False
                elif seen is not None:
                    # Nothing delivered since the last tick. A pause
                    # under MONITOR_STALL_S is host jitter; beyond it
                    # the stream has stalled — say so, once per stall.
                    if quiet_since is None:
                        quiet_since = now
                    elif not stall_reported and now - quiet_since >= MONITOR_STALL_S:
                        stall_reported = True
                        await self._send_warning(
                            'monitor: the device has delivered no samples for '
                            '%.0f s — the stream has stalled, so the scope is '
                            'paused rather than scrolling. Reconfigure, or '
                            'check the interface\'s USB connection.'
                            % (now - quiet_since))
                await asyncio.sleep(tick)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # A send failure (socket closing) or transient recorder error
            # should end the loop quietly, not crash the connection.
            try:
                await self._send_error('monitor stopped: %s' % (exc,))
            except Exception:
                pass

    async def _start_log(self, msg: dict) -> None:
        """Spawn :meth:`_on_log` as a background task and return at once.

        Refuses a second concurrent ``log`` with an ``error`` frame —
        there is one process-global recorder, so two overlapping
        captures would fight over it.  Errors raised inside the task
        produce the same ``error`` frames the inline path did.
        """
        if self._log_task is not None and not self._log_task.done():
            await self._send_error(
                'a log is already in flight on this connection; '
                'send cancel first')
            return
        self._log_cancel = threading.Event()
        self._log_task = asyncio.create_task(self._run_log(msg))

    async def _run_log(self, msg: dict) -> None:
        """Task body: run one ``log``, reporting failures as ``error``.

        Mirrors :meth:`dispatch`'s catch-all so a rejected or broken
        capture still answers the client rather than dying silently in
        a background task.  A cancelled capture
        (:class:`acquisition.CaptureCancelled`) is NOT an error — the
        ``status/cancelled`` frame is :meth:`_on_cancel`'s to send.
        """
        try:
            await self._on_log(msg)
        except acquisition.CaptureCancelled:
            pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            with contextlib.suppress(Exception):
                await self._send_error('%s: %s' % (type(exc).__name__, exc))

    async def _on_log(self, msg: dict) -> None:
        if streams.REC is None or self.settings is None:
            await self._send_error('log requires configure first')
            return

        settings = self.settings
        duration = msg.get('duration')
        if duration is not None:
            settings.stored_time = float(duration)

        pretrigger = msg.get('pretrigger')
        if pretrigger is None:
            settings.pretrig_samples = None
        elif isinstance(pretrigger, dict):
            samples = pretrigger.get('samples')
            settings.pretrig_samples = None if samples is None else int(samples)
            if 'threshold' in pretrigger:
                # null = the 5 %-of-full-scale default (options.pretrig_level).
                threshold = pretrigger['threshold']
                settings.pretrig_threshold = (None if threshold is None
                                              else float(threshold))
            if 'channel' in pretrigger:
                settings.pretrig_channel = int(pretrigger['channel'])
            if 'timeout' in pretrigger:
                settings.pretrig_timeout = float(pretrigger['timeout'])
        else:
            await self._send_error('log.pretrigger must be an object or null')
            return

        # Optional stimulus: build the AO waveform here (validation errors
        # surface as a clean `error` before the capture starts). A waveform
        # scaled down to the output rail plays quieter than asked, so its
        # warning goes to the app as a pinned toast too; the capture still
        # runs.
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always', acquisition.OutputRescaledWarning)
                output_array, _generated = _build_output_signal(
                    settings, msg.get('output'))
        except ValueError as exc:
            await self._send_error(str(exc))
            return
        for w in caught:
            if issubclass(w.category, acquisition.OutputRescaledWarning):
                await self._send_warning(str(w.message))
            else:   # recording swallowed it: show it as it would have been
                warnings.showwarning(w.message, w.category, w.filename, w.lineno)

        test_name = msg.get('test_name') or msg.get('testName')

        armed = settings.pretrig_samples is not None
        if armed:
            await self._send_json({'type': 'status', 'event': 'armed',
                                   'streamId': self.stream_id})

        loop = asyncio.get_running_loop()
        cancel_event = self._log_cancel
        capture = asyncio.ensure_future(
            loop.run_in_executor(
                None, _capture_to_dvma, settings, test_name, output_array,
                cancel_event)
        )
        triggered = {'seen': False}
        poll_task = (asyncio.create_task(self._poll_trigger(triggered))
                     if armed else None)
        # The capture may have swapped the live stream onto a different
        # rate (see `_restore_stream_rate`); put it back on EVERY exit —
        # result, cancel or error.  On the success path it must happen
        # BEFORE `log_result` goes out: an earlier cut restored after
        # delivery ("so reopening a device never delays the delivery"),
        # but the client is free to configure/log the moment it has the
        # result, and on real NI hardware the reopen is slow enough that
        # a prompt follow-up either got refused as "already in flight"
        # or raced the restore's device reopen into a DAQmx property-
        # conflict error — both seen live (2026-08-18, cDAQ-9174 +
        # USB-6212 via dev/bridge_hw_check.py).  The `finally` covers
        # the cancel/error exits, where the client has not been
        # answered yet; after the success path it is a cheap no-op.
        try:
            try:
                dvma_bytes, n_samples, n_channels = await capture
            finally:
                if poll_task is not None:
                    poll_task.cancel()
                    try:
                        await poll_task
                    except asyncio.CancelledError:
                        pass

            # Restore the stream before anything client-visible goes out
            # (see the comment above the `try`), and only then decide
            # whether a cancel won — a cancel that landed while the
            # capture was finishing OR while the stream was being
            # restored still wins: the client contract is that
            # `status/cancelled` arrives INSTEAD of `log_result`, never
            # as well as it.
            await self._restore_stream_rate()
            if cancel_event is not None and cancel_event.is_set():
                return

            if self._journal is not None:
                # Stage 3: the journal holds every capture from birth, so a
                # tab closing inside the app's autosave debounce loses
                # nothing. It stays pending until a posted document
                # actually contains it (matched by unique_id), so a
                # capture registered here while the app was already
                # serialising its own document is not cleared by that
                # document's arrival -- see journal's module docstring.
                self._journal.add_capture(dvma_bytes)

            if armed and not triggered['seen']:
                await self._send_json({'type': 'status', 'event': 'timeout',
                                       'streamId': self.stream_id})

            # Data-integrity warning: the acquisition host (PortAudio, or
            # the DAQmx input buffer) dropped input during this capture
            # (see `acquisition.LAST_CAPTURE_OVERFLOWS`).
            # Sent as a `warning` frame, which pins open as a toast in the
            # browser UI — a gap-riddled capture that LOOKS fine is exactly
            # the thing the operator must not miss. The capture itself is
            # still delivered below, warts and all.
            overflows = getattr(acquisition, 'LAST_CAPTURE_OVERFLOWS', 0)
            if overflows:
                await self._send_warning(
                    'capture integrity: the acquisition host dropped input '
                    '%d time(s) during this capture — the data has gaps, '
                    'and TF/coherence computed from it is not trustworthy. '
                    'A busy machine is the usual cause.' % overflows)
            # Same toast for gaps the host never flagged: stretches of
            # exact digital silence inside the capture (a USB audio
            # driver zero-filling lost packets — see
            # `acquisition.exact_zero_dropouts`).
            dropouts = getattr(acquisition, 'LAST_CAPTURE_DROPOUTS', (0, 0.0))
            if dropouts and dropouts[0]:
                await self._send_warning(
                    'capture integrity: the device delivered %d stretch(es) '
                    'of exact digital silence totalling %.0f ms during this '
                    'capture — data is missing there, and TF/coherence '
                    'computed from it is not trustworthy. On a USB sound '
                    'card this is the driver zero-filling lost USB packets: '
                    'try another USB port or cable, without a hub.'
                    % (dropouts[0], 1000.0 * dropouts[1]))

            # Dead-input notices (unplugged optical, phantom power off),
            # one frame listing every issue -- see `acquisition.input_health`.
            health = getattr(acquisition, 'LAST_CAPTURE_INPUT_HEALTH', [])
            if health:
                await self._send_warning(
                    'input health: ' + '; '.join(i['message'] for i in health))

            await self._send_json({
                'type': 'log_result',
                'streamId': self.stream_id,
                'nChannels': n_channels,
                'nSamples': n_samples,
                'fs': float(settings.fs),
                'testName': test_name,
                'byteLength': len(dvma_bytes),
            })
            frame = encode_container(self.stream_id, self._next_seq(),
                                     dvma_bytes, n_channels, n_samples,
                                     float(settings.fs))
            await self.ws.send(frame)
        finally:
            await self._restore_stream_rate()

    async def _restore_stream_rate(self) -> None:
        """Put the live stream back on the configured rate after a capture.

        ``acquisition.log_data`` does not capture at ``settings.fs`` when
        the device cannot run it: it swaps in a COPY of the settings at a
        rate the hardware does run (``streams.select_capture_fs`` —
        oversampled for the digital low-pass, or stepped up to the lowest
        native rate for an off-ladder target), calls
        ``streams.start_stream`` with that copy, and decimates the result
        back down.  Nothing put the stream back, so the process-global
        recorder was left running at the CAPTURE rate while the client
        had been told the configured one.

        That is not cosmetic: :meth:`_monitor_loop` stamps every chunk
        with ``streams.REC.settings.fs``, so after one 10 kHz log on an
        8 kHz-floor interface the live scope and its FFT were reading a
        frequency axis 1.6x out — and stayed that way until the next
        ``configure``.

        Re-opens the stream with whatever the monitor was last opened on
        (``_stream_settings`` — not necessarily ``self.settings``; see
        :meth:`_open_live_stream`), and only when the RATES differ, so
        an ordinary log costs no teardown at all.  Rate is the whole
        test: it is what the client was told and what its axis is drawn
        against, so a capture that happened to run at the monitor's rate
        may keep its stream, buffer geometry and all.  Runs in the
        executor because opening a device blocks.  A failure to reopen
        is reported and swallowed: the capture that just succeeded still
        gets delivered.

        Called on the success path BEFORE ``log_result`` is sent — the
        client may configure/log again the moment it has the result, so
        any device reopen still in flight at that point races the next
        command (seen live on NI hardware, 2026-08-18) — and again from
        ``_on_log``'s ``finally`` as the backstop for the cancel/error
        exits, where the rates-equal early return makes the repeat call
        free.  On a reopen failure the ``error`` frame therefore now
        arrives just BEFORE the ``log_result`` it annotates.
        """
        rec = streams.REC
        settings = self._stream_settings or self.settings
        if rec is None or settings is None:
            return
        try:
            live = float(rec.settings.fs)
            target = float(settings.fs)
        except (AttributeError, TypeError, ValueError):
            return
        if abs(live - target) < 1e-6:
            return
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, streams.start_stream, settings)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            with contextlib.suppress(Exception):
                await self._send_error(
                    'capture ran at %g Hz; could not reopen the %g Hz '
                    'monitor stream afterwards (%s) — reconfigure to restore '
                    'the live view.' % (live, target, exc))

    async def _poll_trigger(self, triggered: dict) -> None:
        """Emit a one-shot ``triggered`` status when the recorder arms.

        Polls ``streams.REC.trigger_detected`` at :data:`PRETRIG_POLL_HZ`
        from the event loop while a pretriggered capture blocks in the
        executor thread.  Sets ``triggered['seen']`` and sends the status
        frame the first time the flag is observed True, then returns; the
        caller cancels this task once the capture completes.  Best-effort:
        ``MockRecorder`` never triggers (so this only ever times out under
        the mock). Both hardware recorders raise the flag at the crossing
        itself and hold it until ``log_data`` resets it after the capture
        (the NI recorder since 2026-09-10 — before that it raised the flag
        only when the window was already complete, so an impulse test
        showed "waiting for trigger" throughout and reported a timeout or
        a trigger depending on which won the race with the reset), so
        the poll misses it only on a capture shorter than one poll tick —
        the authoritative outcome is the following ``log_result``.
        """
        tick = 1.0 / PRETRIG_POLL_HZ
        while True:
            rec = streams.REC
            if rec is not None and getattr(rec, 'trigger_detected', False):
                triggered['seen'] = True
                try:
                    await self._send_json({'type': 'status',
                                           'event': 'triggered',
                                           'streamId': self.stream_id})
                except Exception:
                    pass
                return
            await asyncio.sleep(tick)

    async def _on_cancel(self) -> None:
        """Cancel the in-flight log, or (if there is none) the monitor.

        **During a log** the capture is stopped cooperatively: the
        worker thread cannot be killed from here, so the
        ``threading.Event`` it polls is set and ``log_data`` unwinds —
        stopping any stimulus on the way — within
        :data:`acquisition.CANCEL_POLL_INTERVAL`.  The client then gets
        ``status/cancelled`` **instead of** ``log_result``; no container
        frame follows.  The monitor is deliberately left running: the
        operator cancelled a capture, not the oscilloscope.

        **With no log in flight** this is the original behaviour — stop
        the monitor feed, then acknowledge.

        A capture blocked inside SAME-DEVICE soundcard playback is
        released within :data:`acquisition.CANCEL_POLL_INTERVAL`: that
        path plays through the capture stream's own duplex output, and
        its wait polls this same cancel event
        (`streams._DuplexOutputAdapter.write`). Still best-effort at
        the edges: playback on a SEPARATE output device blocks inside
        ``sd.OutputStream.write`` and cannot be interrupted mid-write,
        and if the worker has not unwound within
        :data:`CANCEL_JOIN_TIMEOUT` seconds the acknowledgement is sent
        anyway.  Either way the log task suppresses its own result once
        the event is set, so a late finisher cannot leak a
        ``log_result`` after the cancel.
        """
        task = self._log_task
        if task is not None and not task.done():
            if self._log_cancel is not None:
                self._log_cancel.set()
            with contextlib.suppress(asyncio.TimeoutError, Exception):
                await asyncio.wait_for(asyncio.shield(task),
                                       timeout=CANCEL_JOIN_TIMEOUT)
        else:
            await self._stop_monitor()
        await self._send_json({'type': 'status', 'event': 'cancelled',
                               'streamId': self.stream_id})

    async def close(self) -> None:
        """Tear down on disconnect: stop the monitor loop and any log.

        The log now runs as a background task, so a tab closing
        mid-capture would otherwise leave it holding the process-global
        recorder and writing to a dead socket.  Cancel it the same
        cooperative way ``cancel`` does, bounded by
        :data:`CANCEL_JOIN_TIMEOUT`. A settings push still waiting on
        this tab is answered ``gone`` at once rather than left to time
        out.
        """
        for fut in list(self._settings_waiters.values()):
            if not fut.done():
                fut.set_result({'outcome': 'gone'})
        await self._stop_monitor()
        task = self._log_task
        if task is not None and not task.done():
            if self._log_cancel is not None:
                self._log_cancel.set()
            with contextlib.suppress(asyncio.TimeoutError, Exception):
                await asyncio.wait_for(asyncio.shield(task),
                                       timeout=CANCEL_JOIN_TIMEOUT)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


# ---- CLI ----

def _load_settings_file(path: str) -> dict:
    """Load and parse the ``--settings`` JSON file into a dict.

    Raises ``SystemExit`` with a clear message if the file is missing or
    not a JSON object, so a bad launch fails fast rather than serving a
    broken ``/config``.
    """
    p = Path(path)
    if not p.is_file():
        raise SystemExit('--settings file not found: %s' % path)
    try:
        data = json.loads(p.read_text())
    except ValueError as exc:
        raise SystemExit('--settings is not valid JSON: %s' % exc)
    if not isinstance(data, dict):
        raise SystemExit('--settings must be a JSON object, got %s'
                         % type(data).__name__)
    return data


def app_url(url, beta=False):
    """The address that opens the app, with or without its hidden stages.

    Returns ``url`` unchanged, or with ``?beta=1`` appended when ``beta``
    is true. That query lists the app's stages that are not yet ready for
    general use (marked beta once shown); finished and beta stages are
    listed either way.

    Args:
        url (str): Where the app is served, with a trailing slash.
        beta (bool): Whether to add the ``?beta=1`` switch.
    """
    return url + '?beta=1' if beta else url


def build_arg_parser() -> argparse.ArgumentParser:
    """Construct the ``pydvma-serve`` argument parser."""
    parser = argparse.ArgumentParser(
        prog='pydvma-serve',
        description='Local acquisition bridge for the pydvma browser UI.',
    )
    parser.add_argument('--port', type=int, default=DEFAULT_PORT,
                        help='TCP port to listen on (default: %d)' % DEFAULT_PORT)
    parser.add_argument('--host', default=DEFAULT_HOST,
                        help='bind address (default: %s, loopback only)' % DEFAULT_HOST)
    parser.add_argument('--ui-dir', default=None,
                        help='directory of the built UI to serve (default: '
                             '<repo>/webui/dist in a checkout, else the UI '
                             'packaged in the installed wheel)')
    parser.add_argument('--settings', default=None,
                        help='JSON file pre-loaded and served at /config')
    parser.add_argument('--session-dir', default=None,
                        help='where session spill/recovery files live '
                             '(default: the system temp dir). Mainly for '
                             'tests/e2e, to isolate a run\'s spill files '
                             'from a real serve session\'s.')
    parser.add_argument('--save-dir', default=None,
                        help='the app\'s starting working folder, where Save '
                             'and Load open (default: the folder this '
                             'command is run from)')
    parser.add_argument('--driver', default='auto',
                        choices=['auto', 'mock', 'soundcard', 'nidaq'],
                        help="device_driver for configure messages that omit "
                             "one. 'auto' (default) records from the OS "
                             "default input soundcard when there is one "
                             "(the device the UI's Default row names) and "
                             "from the mock signal generator otherwise; the "
                             "other values force that backend's default.")
    parser.add_argument('--open', action='store_true',
                        help='open the served UI in a web browser on start')
    parser.add_argument('--beta', action='store_true',
                        help='open the app with the stages that are not yet '
                             'ready for general use listed too (adds '
                             '?beta=1 to its address)')
    parser.add_argument('--list-devices', action='store_true',
                        help='print what is plugged in — grouped by physical '
                             'device, with the recommended backend marked and '
                             'each one\'s calibration status — then exit '
                             'without starting the server')
    parser.add_argument('--list-kind', default='input',
                        choices=['input', 'output', 'all'],
                        help='which direction --list-devices reports '
                             '(default: input)')
    return parser


def main(argv=None) -> int:
    """CLI entry point for ``pydvma-serve`` / ``python -m pydvma.serve``.

    Parses arguments, builds a :class:`BridgeServer`, optionally opens a
    browser, and runs until interrupted (Ctrl-C exits cleanly).
    """
    args = build_arg_parser().parse_args(argv)

    if args.list_devices:
        # The pre-choice step: see what is present, and what pydvma
        # knows about it, BEFORE committing an index to a settings file.
        from . import devices as _devices
        print(_devices.format_inventory(kind=args.list_kind))
        return 0

    ui_dir = _resolve_ui_dir(args.ui_dir)

    settings_json = _load_settings_file(args.settings) if args.settings else {}

    try:
        server = BridgeServer(
            host=args.host, port=args.port, ui_dir=ui_dir,
            settings_json=settings_json, default_driver=args.driver,
            session_dir=args.session_dir, save_dir=args.save_dir,
        )
    except ValueError as exc:                # a --save-dir that is not a folder
        raise SystemExit(str(exc))

    url = 'http://%s:%d/' % (args.host, args.port)
    print('pydvma serve listening on %s (ws at %s/ws, driver=%s)'
          % (url, url.rstrip('/'), args.driver), file=sys.stderr)
    if ui_dir is None:
        print('  no built UI found; serving the bridge + a help page. '
              'Build webui/dist or pass --ui-dir.', file=sys.stderr)
    else:
        print('  serving UI from %s' % ui_dir, file=sys.stderr)
    print('  working folder (Save and Load): %s' % server.save_folder.path,
          file=sys.stderr)
    if server.recovered_session_path is not None:
        # Adopted at BridgeServer construction time, well before bind --
        # the app's recovery flow is where the operator actually acts on
        # it, so this note stays a plain heads-up naming the file.
        print('  a session from a previous pydvma-serve run is available '
              '(%s) — the app will offer to recover it'
              % server.recovered_session_path, file=sys.stderr)
    if args.beta:
        print('  with beta stages: %s' % app_url(url, True), file=sys.stderr)
    if args.open:
        webbrowser.open(app_url(url, args.beta))

    try:
        asyncio.run(server.run())
    except KeyboardInterrupt:
        print('\npydvma serve stopped.', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
