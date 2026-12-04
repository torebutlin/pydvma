"""Mac/Linux/Windows-runnable tests for the ``pydvma serve`` bridge.

Exercise the WebSocket protocol (`pydvma.serve`) end-to-end against the
hardware-free ``device_driver='mock'`` backend — no soundcard or NI
device is opened.  Covers:

* header encode/decode round-trip and the incremental monitor cursor
  (pure-unit, no server),
* the live protocol: hello→capabilities, configure→MySettings/REC,
  monitor frames with deterministic Mock sine content, log→loadable
  ``.dvma``, unknown-key + cancel error paths, two-client / reconnect,
* the HTTP surface: ``/config`` and the no-UI 404 page.

Live tests spin the asyncio server up on an ephemeral loopback port in
the running event loop (no threads, no ``pytest-asyncio`` needed —
each test wraps its scenario in ``asyncio.run``).
"""
import asyncio
import io
import json
import os
import time
import urllib.request
from pathlib import Path

import numpy as np
import pytest

import pydvma as dvma
from pydvma import streams, container, options
from pydvma import serve as serve_mod
from pydvma import engine_host
from pydvma.journal import SessionJournal

from websockets.asyncio.client import connect


@pytest.fixture(autouse=True)
def _clean_streams_state():
    """Reset module-level recorder globals before and after each test
    (mirrors tests/test_acquisition_mock.py)."""
    streams.REC = None
    streams.REC_MOCK = None
    yield
    if streams.REC is not None:
        try:
            streams.REC.end_stream()
        except Exception:
            pass
    streams.REC = None
    streams.REC_MOCK = None


#: Set by `_isolated_session_dir` for the duration of each test; read by
#: `_start_server` as its `session_dir` default.
_TEST_SESSION_DIR = None


@pytest.fixture(autouse=True)
def _isolated_session_dir(tmp_path_factory):
    """Give every server ``_start_server`` spawns in this test its own
    throwaway ``session_dir``.

    ``BridgeServer``'s real default ``session_dir`` is the system temp
    dir. Without this fixture, any live-server test whose server binds
    and spills a document (e.g. a ``journal_set`` op — see
    ``pydvma.journal.SessionJournal._spill``) would leave a real
    ``pydvma-session-<port>.dvma`` file behind in the ACTUAL system temp
    dir after the test ends, and every subsequent ``BridgeServer``
    construction anywhere on the machine — including a real
    ``pydvma-serve`` a developer starts later — would have its startup
    recovery scan see it. One fresh directory per test function
    (``tmp_path_factory.mktemp('sessions')``) makes that impossible:
    nothing in THIS MODULE ever touches, writes to, or scans the real
    system temp dir. (``tests/test_engine_host.py`` carries its own
    copy of this same fixture for its own ``BridgeServer``-spawning
    tests.)
    """
    global _TEST_SESSION_DIR
    _TEST_SESSION_DIR = tmp_path_factory.mktemp('sessions')
    yield
    _TEST_SESSION_DIR = None


# ---- server harness ------------------------------------------------------

async def _start_server(**kwargs):
    """Start a BridgeServer on an ephemeral loopback port.

    ``session_dir`` defaults to this test's isolated scratch directory
    (see ``_isolated_session_dir``) rather than ``BridgeServer``'s own
    real-system-temp-dir default — pass ``session_dir=...`` explicitly
    to test recovery/pruning against a directory this test controls
    directly.

    Returns ``(server, task, port)``; caller must ``_stop_server(task)``.
    """
    kwargs.setdefault('default_driver', 'mock')
    kwargs.setdefault('session_dir', _TEST_SESSION_DIR)
    server = serve_mod.BridgeServer(host='127.0.0.1', port=0, **kwargs)
    task = asyncio.create_task(server.run())
    for _ in range(500):
        if server.sockets:
            break
        await asyncio.sleep(0.005)
    else:
        task.cancel()
        raise RuntimeError('server did not bind in time')
    port = server.sockets[0].getsockname()[1]
    return server, task, port


async def _stop_server(task):
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


def _ws_url(port):
    return 'ws://127.0.0.1:%d/ws' % port


async def _send(ws, **msg):
    await ws.send(json.dumps(msg))


async def _recv_json(ws, timeout=5.0):
    """Receive the next TEXT frame as a decoded dict (skips binary)."""
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        if isinstance(raw, (bytes, bytearray)):
            continue
        return json.loads(raw)


async def _recv_binary(ws, timeout=5.0):
    """Receive the next BINARY frame (skips text)."""
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        if isinstance(raw, (bytes, bytearray)):
            return bytes(raw)


def run_async(coro_fn):
    """Run an async scenario to completion in a fresh event loop."""
    return asyncio.run(coro_fn())


# ---- unit: header encode/decode -----------------------------------------

class TestHeaderCodec:

    def test_chunk_header_roundtrip(self):
        data = np.arange(12, dtype=float).reshape(4, 3)  # 4 samples, 3 ch
        frame = serve_mod.encode_chunk(stream_id=7, seq=42, data=data, fs=8000.0)
        assert len(frame) == serve_mod.HEADER_SIZE + 4 * 3 * 4
        hdr = serve_mod.decode_header(frame)
        assert hdr['magic'] == serve_mod.MAGIC
        assert hdr['ver'] == serve_mod.PROTOCOL_VERSION
        assert hdr['msgType'] == serve_mod.MSG_CHUNK
        assert hdr['dtype'] == serve_mod.DTYPE_F32
        assert hdr['streamId'] == 7
        assert hdr['nChannels'] == 3
        assert hdr['seq'] == 42
        assert hdr['nSamples'] == 4
        assert hdr['fs'] == pytest.approx(8000.0)
        payload = np.frombuffer(frame[serve_mod.HEADER_SIZE:], dtype='<f4')
        payload = payload.reshape(4, 3)
        np.testing.assert_allclose(payload, data, atol=1e-6)

    def test_container_header(self):
        blob = b'PK\x03\x04 fake dvma bytes'
        frame = serve_mod.encode_container(3, 0, blob, n_channels=2,
                                           n_samples=200, fs=44100.0)
        hdr = serve_mod.decode_header(frame)
        assert hdr['msgType'] == serve_mod.MSG_CONTAINER
        assert hdr['dtype'] == serve_mod.DTYPE_BYTES
        assert hdr['nChannels'] == 2
        assert hdr['nSamples'] == 200
        assert frame[serve_mod.HEADER_SIZE:] == blob

    def test_decode_rejects_bad_magic(self):
        bad = bytes([0x00]) + b'\x00' * (serve_mod.HEADER_SIZE - 1)
        with pytest.raises(ValueError, match='magic'):
            serve_mod.decode_header(bad)


# ---- unit: incremental monitor cursor -----------------------------------

class TestMonitorCursor:

    def test_incremental_slices_tile_without_overlap(self):
        """Simulate a scrolling recorder buffer and confirm the tail
        slices the bridge would ship tile the timeline with no overlap
        and no gaps (the core incremental-scheme invariant)."""
        fs = 1000.0
        buffer_len = 100
        cursor = serve_mod._MonitorCursor(fs, buffer_len)
        cursor.start(0.0)

        # Producer: absolute sample indices. Buffer initially holds
        # [0, buffer_len); each 20 ms tick produces round(fs*dt)=20 more.
        total = buffer_len
        collected = []
        for k in range(1, 11):
            now = k * 0.020
            total += 20  # producer advanced by exactly the estimate
            osc = np.arange(total - buffer_len, total)  # newest window
            n_new, overrun = cursor.take(now)
            assert n_new == 20
            assert overrun is False
            tail = osc[buffer_len - n_new:]  # what the bridge ships
            collected.append(tail)

        allsamples = np.concatenate(collected)
        expected = np.arange(buffer_len, buffer_len + 20 * 10)
        np.testing.assert_array_equal(allsamples, expected)
        # strictly increasing ⇒ no duplicate/overlapping samples
        assert np.all(np.diff(allsamples) == 1)

    def test_overrun_caps_at_buffer_len(self):
        cursor = serve_mod._MonitorCursor(1000.0, 100)
        cursor.start(0.0)
        n_new, overrun = cursor.take(1.0)  # 1 s ⇒ 1000 samples, capped
        assert overrun is True
        assert n_new == 100

    def test_take_before_start_raises(self):
        cursor = serve_mod._MonitorCursor(1000.0, 100)
        with pytest.raises(RuntimeError):
            cursor.take(0.1)


# ---- unit: capabilities --------------------------------------------------

def test_build_capabilities_shape():
    cap = serve_mod.build_capabilities()
    assert cap['v'] == serve_mod.PROTOCOL_VERSION
    assert 'mock' in cap['backends']           # mock is always available
    assert set(cap['devices'].keys()) == {'soundcard', 'nidaq'}
    assert cap['pretrigger'] is True
    assert cap['ao'] is True                   # mock backend always outputs
    # Wave-C per-device cap maps (were {} / None placeholders in v1).
    assert isinstance(cap['fs_ladders'], dict)
    assert isinstance(cap['max_channels'], dict)
    assert isinstance(cap['device_caps'], dict)
    # The mock backend has a stable stub entry in device_caps.
    assert cap['device_caps']['mock:0']['ao'] is True


def test_build_capabilities_includes_nidaq_caps_when_present(monkeypatch):
    """The nidaq branch of build_capabilities wires enumerate_devices +
    entry_capabilities into the per-device maps. nidaqmx never imports on
    Mac, so fake the backend to exercise the assembly here."""
    fake_entry = {
        'name': 'cDAQ1', 'product_type': 'cDAQ-9174', 'is_chassis': True,
        'ai_channel_count': 4, 'ao_channel_count': 2,
        'module_names': ['cDAQ1Mod1', 'cDAQ1Mod2'],
        'module_ai_counts': {'cDAQ1Mod1': 4, 'cDAQ1Mod2': 0},
        'module_ao_counts': {'cDAQ1Mod1': 0, 'cDAQ1Mod2': 2},
    }
    fake_caps = {
        'ai_max_rate': 51200.0, 'ai_min_rate': 1613.0,
        'ao_max_rate': 51200.0, 'ao_min_rate': 1613.0,
        'simultaneous': True, 'iepe_supported': True,
        'iepe_currents': [0.002],
        'terminal_configs': ['DAQmx_Val_PseudoDiff'], 'ao_supported': True,
    }
    monkeypatch.setattr(serve_mod.streams, 'ni', object())
    monkeypatch.setattr(serve_mod._ni_backend, 'enumerate_devices',
                        lambda: [dict(fake_entry)])
    monkeypatch.setattr(serve_mod._ni_backend, 'entry_capabilities',
                        lambda e: dict(fake_caps))

    cap = serve_mod.build_capabilities()
    assert 'nidaq' in cap['backends']
    entry = cap['devices']['nidaq'][0]
    assert entry['name'] == 'cDAQ1'
    assert entry['caps']['simultaneous'] is True     # inline caps on entry
    dc = cap['device_caps']['nidaq:0']
    assert dc['simultaneous'] is True and dc['iepe_supported'] is True
    assert dc['ao'] is True
    assert cap['max_channels']['nidaq:0'] == {'input': 4, 'output': 2}
    # fs ladder bounded by [ai_min_rate, ai_max_rate].
    ladder = cap['fs_ladders']['nidaq:0']
    assert ladder and all(1613.0 <= r <= 51200.0 for r in ladder)


def test_build_capabilities_soundcard_per_device_caps():
    """When sounddevice is importable, each soundcard device carries its
    own fs-ladder + channel counts keyed by ``soundcard:<index>``."""
    if streams.sd is None:
        pytest.skip('sounddevice not available')
    cap = serve_mod.build_capabilities()
    assert 'soundcard' in cap['backends']
    names = cap['devices']['soundcard']
    if not names:
        pytest.skip('no soundcard devices enumerated')
    for i in range(len(names)):
        did = 'soundcard:%d' % i
        assert did in cap['device_caps']
        assert did in cap['fs_ladders']
        assert did in cap['max_channels']
        c = cap['device_caps'][did]
        assert set(c) >= {'max_input_channels', 'max_output_channels',
                          'default_samplerate', 'candidate_rates', 'ao'}
        assert cap['max_channels'][did]['input'] == c['max_input_channels']
        assert isinstance(cap['fs_ladders'][did], list)


def test_build_capabilities_advertises_journal():
    caps = serve_mod.build_capabilities()
    assert caps['engine']['journal'] is True


# ---- unit: output-signal builder ----------------------------------------

class TestBuildOutputSignal:

    def _settings(self, **kw):
        base = dict(device_driver='mock', channels=2, fs=8000, chunk_size=100,
                    num_chunks=4, viewed_time=None, output_channels=1)
        base.update(kw)
        return dvma.MySettings(**base)

    def test_none_spec_returns_no_output(self):
        s = self._settings()
        assert serve_mod._build_output_signal(s, None) == (None, False)

    def test_type_none_returns_no_output(self):
        s = self._settings()
        y, gen = serve_mod._build_output_signal(s, {'type': 'none'})
        assert y is None and gen is False

    def test_sweep_builds_waveform(self):
        s = self._settings()
        y, gen = serve_mod._build_output_signal(
            s, {'type': 'sweep', 'amp': 0.05, 'f1': 100, 'f2': 1000,
                'duration': 0.1})
        assert gen is True
        assert y.shape == (int(0.1 * s.output_fs), s.output_channels)
        assert np.max(np.abs(y)) <= s.output_vmax() + 1e-9

    def test_white_aliases_uniform(self):
        s = self._settings()
        y, gen = serve_mod._build_output_signal(
            s, {'type': 'white', 'amp': 0.05, 'f1': 100, 'f2': 1000,
                'duration': 0.1})
        assert gen is True and y.shape[1] == s.output_channels

    def test_unknown_type_rejected(self):
        s = self._settings()
        with pytest.raises(ValueError, match='unknown output type'):
            serve_mod._build_output_signal(s, {'type': 'square'})

    def test_unknown_key_rejected(self):
        s = self._settings()
        with pytest.raises(ValueError, match='unknown output key'):
            serve_mod._build_output_signal(
                s, {'type': 'sweep', 'bogus': 1})

    def test_nyquist_violation_rejected(self):
        s = self._settings(fs=8000)
        with pytest.raises(ValueError, match='Nyquist'):
            serve_mod._build_output_signal(
                s, {'type': 'sweep', 'f1': 0, 'f2': 5000})  # > 4000 = fs/2


# ---- unit: output-signal builder -- multisine (BLA) ----------------------

class TestBuildOutputSignalMultisine:
    """`_build_output_signal` gains a `'multisine'` type for Schoukens BLA
    captures, delegating to `acquisition.multisine_generator`.  See
    dev/plans/2026-08-10-schoukens-bla-design.md and
    tests/test_multisine.py (the generator's own contract, not duplicated
    here)."""

    def _settings(self, **kw):
        base = dict(device_driver='mock', channels=2, fs=8000, chunk_size=100,
                    num_chunks=4, viewed_time=None, output_channels=2,
                    output_fs=8000)
        base.update(kw)
        return dvma.MySettings(**base)

    def _spec(self, **overrides):
        spec = dict(type='multisine', amp=0.05, n_samples=64, k1=4, k2=10,
                    p_periods=3, t_periods=2, seed=42, m=0, e=0, n_exc=2)
        spec.update(overrides)
        return spec

    def test_multisine_builds_waveform(self):
        s = self._settings()
        spec = self._spec()
        y, gen = serve_mod._build_output_signal(s, spec)
        assert gen is True
        n_periods = spec['t_periods'] + spec['p_periods']
        assert y.shape == (n_periods * spec['n_samples'], spec['n_exc'])

    def test_multisine_siso(self):
        s = self._settings(output_channels=1)
        spec = self._spec(n_exc=1, e=0)
        y, gen = serve_mod._build_output_signal(s, spec)
        assert gen is True
        n_periods = spec['t_periods'] + spec['p_periods']
        assert y.shape == (n_periods * spec['n_samples'], 1)

    def test_unknown_key_rejected_lists_multisine_keys(self):
        s = self._settings()
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(
                s, self._spec(bogus=1))
        msg = str(excinfo.value)
        assert 'unknown output key' in msg
        # names the BRANCH: 'f1' rejected by a multisine spec reads like
        # a typo unless the message says which keyset was applied.
        assert 'multisine' in msg
        assert 'bogus' in msg
        # the allowed-keys list quoted back must be the multisine keyset,
        # not the classic sweep/gaussian/uniform one.
        assert 'n_samples' in msg
        assert 'k1' in msg
        assert 'f1' not in msg

    def test_missing_keys_are_all_listed(self):
        """A half-built spec is usually missing several keys; naming one
        at a time costs a round trip per key."""
        s = self._settings()
        spec = self._spec()
        for key in ('k1', 'k2', 'seed'):
            del spec[key]
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, spec)
        msg = str(excinfo.value)
        for key in ('k1', 'k2', 'seed'):
            assert repr(key) in msg

    def test_int_keys_derived_from_the_keyset(self):
        """The int-field tuple is derived from the accepted keyset, so
        the two cannot drift apart when a key is added."""
        assert set(serve_mod._MULTISINE_INT_KEYS) == (
            serve_mod._OUTPUT_SPEC_KEYS_MULTISINE - {'type', 'amp'})

    @pytest.mark.parametrize('key', [
        'n_samples', 'k1', 'k2', 'p_periods', 't_periods', 'seed', 'm', 'e',
        'n_exc',
    ])
    def test_whole_float_int_field_accepted(self, key):
        """JSON has no integer type, so a wire value of 64.0 is a
        legitimate spelling of 64 and must be accepted."""
        s = self._settings()
        spec = self._spec(**{key: float(self._spec()[key])})
        y, gen = serve_mod._build_output_signal(s, spec)
        assert gen is True

    def test_non_integral_float_int_field_rejected(self):
        s = self._settings()
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, self._spec(k2=10.5))
        msg = str(excinfo.value)
        assert repr('k2') in msg
        assert 'integer' in msg

    def test_bool_int_field_rejected(self):
        """JSON true/false is an int subclass in Python — it must not
        slip into a numeric spec field."""
        s = self._settings()
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, self._spec(n_exc=True))
        assert repr('n_exc') in str(excinfo.value)

    def test_bool_amp_rejected(self):
        s = self._settings()
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, self._spec(amp=True))
        assert repr('amp') in str(excinfo.value)

    @pytest.mark.parametrize('bad', [float('nan'), float('inf'),
                                      float('-inf')])
    def test_non_finite_amp_rejected(self, bad):
        """Bare JSON has no NaN/Infinity, but a permissive encoder can
        emit them — and the generator's peak guard is a `>` comparison,
        which is False for NaN, so a NaN amplitude would reach the DAC as
        an all-NaN buffer with nothing raising."""
        s = self._settings()
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, self._spec(amp=bad))
        msg = str(excinfo.value)
        assert repr('amp') in msg
        assert 'finite' in msg

    @pytest.mark.parametrize('missing', [
        'amp', 'n_samples', 'k1', 'k2', 'p_periods', 't_periods',
        'seed', 'm', 'e', 'n_exc',
    ])
    def test_missing_required_key_names_it(self, missing):
        s = self._settings()
        spec = self._spec()
        del spec[missing]
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, spec)
        # quoted form guards against trivial substring hits for short
        # keys like 'm'/'e' (e.g. "missing" itself contains 'm').
        assert repr(missing) in str(excinfo.value)

    @pytest.mark.parametrize('key', [
        'n_samples', 'k1', 'k2', 'p_periods', 't_periods', 'seed', 'm', 'e',
        'n_exc',
    ])
    def test_non_numeric_int_field_rejected(self, key):
        s = self._settings()
        spec = self._spec(**{key: 'not-a-number'})
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, spec)
        msg = str(excinfo.value)
        # quoted key name -- guards against 'not-a-number' itself
        # containing letters like 'm'/'e' that would trivially match a
        # bare substring check.
        assert repr(key) in msg

    def test_non_numeric_amp_rejected(self):
        s = self._settings()
        spec = self._spec(amp='loud')
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, spec)
        assert repr('amp') in str(excinfo.value)

    def test_duration_key_rejected_with_explanatory_message(self):
        s = self._settings()
        spec = self._spec(duration=0.5)
        with pytest.raises(ValueError) as excinfo:
            serve_mod._build_output_signal(s, spec)
        msg = str(excinfo.value)
        assert 'duration' in msg
        # explains WHY: duration is derived, not an accepted input.
        assert 'derived' in msg
        assert 'n_samples' in msg

    def test_generator_bin_validation_propagates(self):
        """`_build_output_signal` must not duplicate multisine_generator's
        own k1/k2/N bin-sanity checks -- it just has to let the ValueError
        through unmodified."""
        s = self._settings()
        spec = self._spec(k1=10, k2=4)   # k1 > k2: illegal
        with pytest.raises(ValueError, match='k1'):
            serve_mod._build_output_signal(s, spec)

    def test_generator_peak_guard_propagates(self):
        s = self._settings(output_VmaxSC=0.001)
        spec = self._spec(amp=0.5)   # will blow the tiny rail
        with pytest.raises(ValueError, match='rail'):
            serve_mod._build_output_signal(s, spec)

    def test_amp_maps_to_amp_rms(self):
        """`amp` in the wire spec is the generator's `amp_rms` -- confirm
        the RMS of one period matches, the same way test_multisine.py's
        TestRmsLevel pins the generator itself."""
        spec = self._spec(amp=0.2, n_exc=1)
        s = self._settings(output_VmaxSC=10.0, output_channels=1)
        y, gen = serve_mod._build_output_signal(s, spec)
        N = spec['n_samples']
        rms = np.sqrt(np.mean(y[:N] ** 2, axis=0))
        assert np.allclose(rms, 0.2, rtol=1e-9)


# ---- live: hello / configure --------------------------------------------

def test_hello_returns_capabilities():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='hello')
                cap = await _recv_json(ws)
                assert cap['type'] == 'capabilities'
                assert cap['v'] == serve_mod.PROTOCOL_VERSION
                assert 'mock' in cap['backends']
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_configure_creates_rec_with_right_settings():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 3, 'fs': 8000, 'chunk_size': 1000,
                    'num_chunks': 4, 'viewed_time': None,
                })
                status = await _recv_json(ws)
                assert status['type'] == 'status'
                assert status['event'] == 'configured'
                assert status['driver'] == 'mock'
                assert status['fs'] == 8000.0
                assert status['channels'] == 3
                assert status['oscSamples'] == 4000  # num_chunks*chunk_size

                # REC is created in-process with the requested settings.
                assert isinstance(streams.REC, streams.MockRecorder)
                assert streams.REC.settings.channels == 3
                assert streams.REC.settings.fs == 8000
                assert streams.REC.osc_time_data.shape == (4000, 3)
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_configure_rejects_unknown_key():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings={'channels': 2, 'bogus_key': 5})
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'bogus_key' in err['message']
                assert streams.REC is None  # nothing configured
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: monitor feed --------------------------------------------------

def test_monitor_frames_carry_mock_sine():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 3, 'fs': 8000, 'chunk_size': 1000,
                    'num_chunks': 4, 'viewed_time': None,
                })
                status = await _recv_json(ws)
                buffer_len = status['oscSamples']
                fs = status['fs']
                await _send(ws, type='start_monitor')
                # status 'monitoring' then binary frames follow.
                frame = await _recv_binary(ws, timeout=5.0)
                hdr = serve_mod.decode_header(frame)
                assert hdr['magic'] == serve_mod.MAGIC
                assert hdr['msgType'] == serve_mod.MSG_CHUNK
                assert hdr['nChannels'] == 3
                n = hdr['nSamples']
                assert n > 0
                payload = np.frombuffer(frame[serve_mod.HEADER_SIZE:],
                                        dtype='<f4').reshape(n, 3)

                # The frame is the newest `n` samples (tail) of the mock
                # osc buffer: mock fills osc[i, ch] = 0.1*sin(2π·100·(ch+1)·i/fs).
                start = buffer_len - n
                idx = np.arange(start, start + n)
                for ch in range(3):
                    expected = 0.1 * np.sin(2 * np.pi * 100 * (ch + 1) * idx / fs)
                    np.testing.assert_allclose(payload[:, ch], expected, atol=1e-4)

                await _send(ws, type='stop_monitor')
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_monitor_seq_numbers_increase():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings={'channels': 2, 'fs': 8000,
                                      'chunk_size': 1000, 'num_chunks': 4,
                                      'viewed_time': None})
                await _recv_json(ws)
                await _send(ws, type='start_monitor')
                seqs = []
                for _ in range(3):
                    frame = await _recv_binary(ws, timeout=5.0)
                    seqs.append(serve_mod.decode_header(frame)['seq'])
                assert seqs == sorted(seqs)
                assert len(set(seqs)) == len(seqs)  # no repeats
                await _send(ws, type='stop_monitor')
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: log round-trip ------------------------------------------------

def test_log_returns_loadable_dvma():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            test_name='bridge-capture')
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
                assert meta['nChannels'] == 2
                assert meta['nSamples'] == int(0.1 * 8000)
                assert meta['testName'] == 'bridge-capture'

                frame = await _recv_binary(ws, timeout=10.0)
                hdr = serve_mod.decode_header(frame)
                assert hdr['msgType'] == serve_mod.MSG_CONTAINER
                assert meta['byteLength'] == len(frame) - serve_mod.HEADER_SIZE

                # pydvma's own container reader loads the bytes back.
                dvma_bytes = frame[serve_mod.HEADER_SIZE:]
                ds = container.load(io.BytesIO(dvma_bytes))
                assert isinstance(ds, dvma.DataSet)
                assert len(ds.time_data_list) == 1
                td = ds.time_data_list[0]
                assert td.time_data.shape == (int(0.1 * 8000), 2)
                assert td.test_name == 'bridge-capture'
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_with_dropped_input_sends_integrity_warning(monkeypatch):
    """A capture during which the audio host dropped input arrives WITH a
    loud data-integrity ``warning`` frame (a pinned toast in the
    webui, and NOT an error: an error frame rejected the capture) just before its ``log_result`` — never silently. Round-12:
    dropped samples time-warp the capture and quietly destroy TF
    coherence, so the operator must be told at capture time.

    The overflow itself is simulated at the `_capture_to_dvma` seam (the
    mock recorder never overflows): the wrapper runs the real capture and
    then stamps `acquisition.LAST_CAPTURE_OVERFLOWS`, exactly as
    `acquisition.log_data` does after a lossy soundcard capture.
    """
    real_capture = serve_mod._capture_to_dvma

    def lossy_capture(settings, test_name, output=None, cancel_event=None):
        out = real_capture(settings, test_name, output, cancel_event)
        serve_mod.acquisition.LAST_CAPTURE_OVERFLOWS = 3
        return out

    monkeypatch.setattr(serve_mod, '_capture_to_dvma', lossy_capture)

    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None)
                warn = await _recv_json(ws, timeout=10.0)
                assert warn['type'] == 'warning'
                assert 'dropped input 3 time' in warn['message']
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'   # data still delivered
        finally:
            await _stop_server(task)
    try:
        run_async(scenario)
    finally:
        serve_mod.acquisition.LAST_CAPTURE_OVERFLOWS = 0


def test_log_before_configure_errors():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='log', duration=0.1, pretrigger=None)
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'configure' in err['message']
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: output / stimulus --------------------------------------------

def test_configure_forwards_output_kwargs_to_settings():
    """The MySettings output_* fields flow in through configure.settings
    and land on the recorder's settings unchanged."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'num_chunks': 4, 'viewed_time': None,
                    'output_channels': 2, 'output_fs': 16000,
                    'output_VmaxNI': 3.0, 'use_output_as_ch0': True,
                })
                status = await _recv_json(ws)
                assert status['event'] == 'configured'
                s = streams.REC.settings
                assert s.output_channels == 2
                assert s.output_fs == 16000
                assert s.output_VmaxNI == 3.0
                assert s.use_output_as_ch0 is True
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_configure_forwards_output_device_selection():
    """Round-4 item 12: output DEVICE + CHANNEL selection rides the existing
    configure.settings whitelist (output_device_driver / output_device_index /
    output_channels are ordinary MySettings kwargs) — no protocol addition —
    and lands on the recorder's settings unchanged."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'num_chunks': 4, 'viewed_time': None,
                    'output_device_driver': 'mock', 'output_device_index': 0,
                    'output_channels': 2,
                })
                status = await _recv_json(ws)
                assert status['event'] == 'configured'
                s = streams.REC.settings
                assert s.output_device_driver == 'mock'
                assert s.output_device_index == 0
                assert s.output_channels == 2
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_with_rescaled_output_warns_before_capturing():
    """A stimulus that `signal_generator` had to scale down to the output
    rail plays at a fraction of the level asked for. The bridge passes the
    OutputRescaledWarning on as a ``warning`` frame (a pinned toast in the
    app) before the capture, and the capture still goes ahead."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                    'output_channels': 1,
                })
                await _recv_json(ws)
                rail = streams.REC.settings.output_vmax()
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'sweep', 'amp': 4 * rail,
                                    'f1': 100, 'f2': 1000},
                            test_name='too-loud')
                warn = await _recv_json(ws, timeout=10.0)
                assert warn['type'] == 'warning'
                assert 'output rail' in warn['message']
                assert '25%' in warn['message']
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_output_duration_shorter_than_capture():
    """Round-4 item 12: the output-spec `duration` key (already accepted by
    `_build_output_signal`) drives a stimulus SHORTER than the capture; the
    captured set length still follows the CAPTURE duration, and the container
    frame lands as usual."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                    'output_channels': 1,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'sweep', 'amp': 0.05,
                                    'f1': 100, 'f2': 1000, 'duration': 0.05},
                            test_name='out-dur')
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
                # Capture length follows the CAPTURE duration, not the output's.
                assert meta['nSamples'] == int(0.1 * 8000)
                assert meta['nChannels'] == 2  # no use_output_as_ch0 prepend

                frame = await _recv_binary(ws, timeout=10.0)
                assert serve_mod.decode_header(frame)['msgType'] == \
                    serve_mod.MSG_CONTAINER
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_with_output_prepends_stimulus_channel():
    """A `log` carrying an `output` sweep builds the waveform and drives
    log_data(..., output=y); with use_output_as_ch0 the generated signal
    is prepended, so the captured set has channels+output_channels."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                    'output_channels': 1, 'use_output_as_ch0': True,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'sweep', 'amp': 0.05,
                                    'f1': 100, 'f2': 1000, 'duration': 0.1},
                            test_name='with-output')
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
                # 2 input channels + 1 prepended output channel.
                assert meta['nChannels'] == 3

                frame = await _recv_binary(ws, timeout=10.0)
                dvma_bytes = frame[serve_mod.HEADER_SIZE:]
                ds = container.load(io.BytesIO(dvma_bytes))
                td = ds.time_data_list[0]
                assert td.time_data.shape == (int(0.1 * 8000), 3)
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_rejects_unknown_output_key():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'sweep', 'bogus': 1})
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'unknown output key' in err['message']
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_rejects_output_above_nyquist():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'sweep', 'f1': 0, 'f2': 5000})
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'Nyquist' in err['message']
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_with_multisine_output_produces_capture():
    """A `log` carrying a `multisine` output spec drives
    acquisition.multisine_generator (via `_build_output_signal`) and the
    resulting waveform reaches `log_data(..., output=y)` the same as any
    other output type -- BLA-capture wiring, no analysis here."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                    'output_channels': 1,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'multisine', 'amp': 0.05,
                                    'n_samples': 64, 'k1': 4, 'k2': 10,
                                    'p_periods': 2, 't_periods': 1,
                                    'seed': 7, 'm': 0, 'e': 0, 'n_exc': 1},
                            test_name='multisine-capture')
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
                assert meta['nChannels'] == 2   # no use_output_as_ch0 prepend
                assert meta['nSamples'] == int(0.1 * 8000)

                frame = await _recv_binary(ws, timeout=10.0)
                assert serve_mod.decode_header(frame)['msgType'] == \
                    serve_mod.MSG_CONTAINER
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_rejects_multisine_bin_violation():
    """`multisine_generator`'s own bin-sanity ValueError (not duplicated
    in `_build_output_signal`) propagates through the same `error`-frame
    path as the classic-spec validation errors above."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                    'output_channels': 1,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            output={'type': 'multisine', 'amp': 0.05,
                                    'n_samples': 64, 'k1': 10, 'k2': 4,
                                    'p_periods': 2, 't_periods': 1,
                                    'seed': 7, 'm': 0, 'e': 0, 'n_exc': 1})
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'k1' in err['message']
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: pretrigger status events -------------------------------------

def test_pretrigger_armed_then_timeout_then_result():
    """MockRecorder never triggers, so an armed pretriggered log walks the
    timeout fallback: status 'armed' -> status 'timeout' -> log_result ->
    container frame."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1,
                            pretrigger={'samples': 50, 'threshold': 0.2,
                                        'timeout': 0.3},
                            test_name='pretrig-timeout')

                events = []
                meta = None
                for _ in range(10):
                    msg = await _recv_json(ws, timeout=10.0)
                    if msg['type'] == 'status':
                        events.append(msg['event'])
                    elif msg['type'] == 'log_result':
                        meta = msg
                        break
                assert events == ['armed', 'timeout']
                assert meta is not None and meta['testName'] == 'pretrig-timeout'

                # the container frame still follows and loads.
                frame = await _recv_binary(ws, timeout=10.0)
                assert serve_mod.decode_header(frame)['msgType'] == \
                    serve_mod.MSG_CONTAINER
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: cancel --------------------------------------------------------

def test_cancel_stops_monitor():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings={'channels': 1, 'fs': 8000,
                                      'chunk_size': 1000, 'num_chunks': 4,
                                      'viewed_time': None})
                await _recv_json(ws)
                await _send(ws, type='start_monitor')
                await _recv_binary(ws, timeout=5.0)  # at least one frame
                await _send(ws, type='cancel')
                # Drain until we see the cancelled status; frames may be
                # in flight but must stop shortly after.
                saw_cancel = False
                for _ in range(20):
                    raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    if isinstance(raw, str):
                        msg = json.loads(raw)
                        if msg.get('event') == 'cancelled':
                            saw_cancel = True
                            break
                assert saw_cancel
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: two clients + reconnect --------------------------------------

def test_two_clients_get_distinct_stream_ids():
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws_a, \
                       connect(_ws_url(port)) as ws_b:
                await _send(ws_a, type='configure', settings={'channels': 1})
                sa = await _recv_json(ws_a)
                await _send(ws_b, type='configure', settings={'channels': 1})
                sb = await _recv_json(ws_b)
                assert sa['streamId'] != sb['streamId']

            # reconnect a fresh client after both closed — still serves.
            async with connect(_ws_url(port)) as ws_c:
                await _send(ws_c, type='hello')
                cap = await _recv_json(ws_c)
                assert cap['type'] == 'capabilities'
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- live: HTTP surface (/config + no-UI 404) ---------------------------

def _http_get(port, path):
    """Blocking HTTP GET → (status, content_type, body_bytes)."""
    url = 'http://127.0.0.1:%d%s' % (port, path)
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, resp.headers.get('Content-Type'), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Content-Type'), e.read()


def test_config_endpoint_returns_settings_json():
    settings_doc = {'device_driver': 'mock', 'fs': 8000, 'channels': 2}

    async def scenario():
        _server, task, port = await _start_server(settings_json=settings_doc)
        try:
            loop = asyncio.get_running_loop()
            status, ctype, body = await loop.run_in_executor(
                None, _http_get, port, '/config')
            assert status == 200
            assert 'application/json' in ctype
            assert json.loads(body) == settings_doc
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_no_ui_returns_helpful_404():
    async def scenario():
        # ui_dir=None ⇒ no built UI; GET / should give the help page.
        _server, task, port = await _start_server(ui_dir=None)
        try:
            loop = asyncio.get_running_loop()
            status, ctype, body = await loop.run_in_executor(
                None, _http_get, port, '/')
            assert status == 404
            assert b'pydvma serve is running' in body
            assert b'--ui-dir' in body
        finally:
            await _stop_server(task)
    run_async(scenario)


class TestSoundcardNativeRates:
    """The advertised ladder must reflect what the hardware can run.

    ``sd.check_input_settings`` accepts every rate on macOS, so trusting
    it put rates in the UI that the device cannot produce.
    """

    def _caps(self, monkeypatch, native, probe_accepts_everything=True):
        class FakeSd:
            @staticmethod
            def query_devices():
                return [{'name': 'Fake Interface', 'max_input_channels': 2,
                         'max_output_channels': 2, 'default_samplerate': 48000.0}]

            @staticmethod
            def check_input_settings(device=None, channels=None, samplerate=None):
                if not probe_accepts_everything and samplerate > 48000:
                    raise ValueError('nope')

        monkeypatch.setattr(serve_mod.streams, 'sd', FakeSd)
        monkeypatch.setattr(serve_mod, '_soundcard_native_rates', lambda i: list(native))
        return serve_mod._soundcard_device_caps()[1][0]

    def test_native_ladder_is_reported_separately(self, monkeypatch):
        caps = self._caps(monkeypatch, [44100.0, 48000.0, 96000.0])
        assert caps['native_rates'] == [44100, 48000, 96000]

    def test_rates_above_the_hardware_ceiling_are_dropped(self, monkeypatch):
        """The probe accepts 192 kHz on a 96 kHz device; the ladder must not."""
        caps = self._caps(monkeypatch, [44100.0, 48000.0, 96000.0])
        assert 192000 not in caps['candidate_rates']
        assert 176400 not in caps['candidate_rates']

    def test_rates_between_hardware_rungs_are_dropped(self, monkeypatch):
        caps = self._caps(monkeypatch, [44100.0, 96000.0])
        assert 48000 not in caps['candidate_rates']

    def test_low_rates_stay_offered_because_pydvma_decimates(self, monkeypatch):
        """A 44.1 kHz-floor card still delivers the 3 kHz a low-bandwidth
        lab wants — by capturing natively and resampling down."""
        caps = self._caps(monkeypatch, [44100.0, 48000.0])
        assert 8000 in caps['candidate_rates']
        assert 22050 in caps['candidate_rates']

    def test_falls_back_to_probing_when_the_ladder_is_unknown(self, monkeypatch):
        caps = self._caps(monkeypatch, [], probe_accepts_everything=False)
        assert caps['native_rates'] == []
        assert caps['candidate_rates'] == [8000, 11025, 16000, 22050, 32000,
                                           44100, 48000]

    def test_an_eight_kilohertz_floor_still_gets_decimation_targets(self, monkeypatch):
        """The ESI U24 XL's floor IS the bottom of the audio ladder, so
        every 'standard rate below the floor' is the empty set and the
        digital low-pass had nothing at all to deliver on the lab's main
        interface. The sub-audio targets are what it delivers."""
        caps = self._caps(monkeypatch, [8000.0, 16000.0, 32000.0, 44100.0,
                                        48000.0])
        assert caps['native_rates'] == [8000, 16000, 32000, 44100, 48000]
        for rate in (500, 1000, 2000, 3000, 4000, 5000):
            assert rate in caps['candidate_rates'], rate

    def test_the_3c6_lab_rate_is_on_the_list(self, monkeypatch):
        """3000 Hz is the teaching lab's standard rate — the one people
        type — and no sound card runs it."""
        caps = self._caps(monkeypatch, [8000.0, 16000.0, 32000.0, 44100.0,
                                        48000.0])
        assert 3000 in caps['candidate_rates']

    def test_low_targets_do_not_displace_the_standard_ones(self, monkeypatch):
        """Regression pin: a 44.1 kHz-floor card keeps the 8 k–32 k it
        has always offered, and gains the lower targets on top."""
        caps = self._caps(monkeypatch, [44100.0, 48000.0])
        assert caps['candidate_rates'] == [500, 1000, 2000, 3000, 4000, 5000,
                                           8000, 11025, 16000, 22050, 32000,
                                           44100, 48000]

    def test_no_low_targets_below_a_rate_the_device_already_runs(self, monkeypatch):
        """They are DECIMATION targets. A device that runs 4 kHz itself
        needs no help reaching it, and offering 5000 above an 8000 floor
        would offer a rate nothing can produce."""
        caps = self._caps(monkeypatch, [4000.0, 8000.0, 48000.0])
        assert 4000 in caps['candidate_rates']    # native, not a target
        assert 5000 not in caps['candidate_rates']
        assert [r for r in (500, 1000, 2000) if r not in caps['candidate_rates']] == []

    def test_sub_audio_targets_need_a_known_ladder(self, monkeypatch):
        """With no ladder, `select_capture_fs` opens the stream AT the
        target — and a host API that does not do 500 Hz refuses. Offer
        only what the probe accepted."""
        caps = self._caps(monkeypatch, [], probe_accepts_everything=False)
        assert not [r for r in caps['candidate_rates'] if r < 8000]


class TestSoundcardGainModelInCaps:
    """The UI needs the published input levels to preview what a stated
    gain means before a capture commits to it."""

    def _caps(self, monkeypatch, name):
        class FakeSd:
            @staticmethod
            def query_devices():
                return [{'name': name, 'max_input_channels': 4,
                         'max_output_channels': 2, 'default_samplerate': 48000.0}]

            @staticmethod
            def check_input_settings(**kwargs):
                pass

        monkeypatch.setattr(serve_mod.streams, 'sd', FakeSd)
        monkeypatch.setattr(serve_mod, '_soundcard_native_rates', lambda i: [48000.0])
        return serve_mod._soundcard_device_caps()[1][0]

    def test_characterised_device_publishes_modes_and_levels(self, monkeypatch):
        caps = self._caps(monkeypatch, 'Scarlett 2i2 4th Gen')
        assert caps['input_modes'] == ['inst', 'line', 'mic']
        assert caps['max_input_dbu'] == {'line': 22.0, 'inst': 12.0, 'mic': 16.0}
        assert caps['channel_roles'] == ['analogue', 'analogue', 'loopback', 'loopback']
        assert caps['fixed_gain'] is False

    def test_id44_publishes_its_per_channel_gain_model(self, monkeypatch):
        caps = self._caps(monkeypatch, 'Audient iD44')
        assert caps['per_channel_gain'] is True
        assert caps['pad_db'] == 10.0
        assert caps['preferred_fs'] == 48000
        assert caps['mode_channels'] == {'inst': [0, 1]}
        assert caps['gain_range_db']['line'] == [-10.0, 50.0]

    def test_2i2_has_no_per_channel_gain(self, monkeypatch):
        caps = self._caps(monkeypatch, 'Scarlett 2i2 4th Gen')
        assert caps['per_channel_gain'] is False
        assert caps['pad_db'] is None
        assert caps['mode_channels'] is None

    def test_uncharacterised_device_has_empty_gain_model(self, monkeypatch):
        caps = self._caps(monkeypatch, 'Mystery USB Mic')
        assert caps['per_channel_gain'] is False
        assert caps['gain_range_db'] is None
        assert caps['preferred_fs'] is None

    def test_fixed_gain_device_says_so(self, monkeypatch):
        """A gainless interface's full scale is a hardware constant —
        the UI shows it directly instead of asking for a gain."""
        caps = self._caps(monkeypatch, 'U24XL with SPDIF I/O')
        assert caps['fixed_gain'] is True
        assert caps['input_modes'] == ['line']
        assert caps['max_input_dbu'] == {'line': 4.7}

    def test_uncharacterised_device_publishes_empties_not_guesses(self, monkeypatch):
        caps = self._caps(monkeypatch, 'Some Other Interface')
        assert caps['input_modes'] == []
        assert caps['max_input_dbu'] == {}
        assert caps['channel_roles'] == []
        assert caps['fixed_gain'] is False


class TestDeviceIndexReresolution:
    """A device index is a POSITION in an enumeration, not an identity.

    PortAudio renumbers whenever the device list changes — observed live
    on 2026-08-10, a Scarlett 2i2 at index 2 became index 1 once another
    interface left the list. The UI enumerates once on connect, so a
    stale index silently records the wrong device.
    """

    def _conn(self):
        return serve_mod._Connection.__new__(serve_mod._Connection)

    def _names(self, monkeypatch, names):
        class FakeSd:
            @staticmethod
            def query_devices():
                return [{'name': n} for n in names]

        monkeypatch.setattr(serve_mod.streams, 'sd', FakeSd)

    def test_index_unchanged_when_the_name_still_matches(self, monkeypatch):
        self._names(monkeypatch, ['Built-in', 'Scarlett 2i2 4th Gen'])
        idx, note = self._conn()._reresolve_device_index('soundcard', 1,
                                                         'Scarlett 2i2 4th Gen')
        assert (idx, note) == (1, None)

    def test_follows_the_device_when_it_moves(self, monkeypatch):
        """The real failure: the user picked a DEVICE, not a number."""
        self._names(monkeypatch, ['Built-in', 'Scarlett 2i2 4th Gen', 'BlackHole 2ch'])
        idx, note = self._conn()._reresolve_device_index('soundcard', 2,
                                                         'Scarlett 2i2 4th Gen')
        assert idx == 1
        assert 'moved from device index 2 to 1' in note

    def test_raises_when_the_device_is_gone(self, monkeypatch):
        """Recording silence under the right name is the worst outcome."""
        self._names(monkeypatch, ['Built-in', 'BlackHole 2ch'])
        with pytest.raises(ValueError, match='no longer connected'):
            self._conn()._reresolve_device_index('soundcard', 1,
                                                 'Scarlett 2i2 4th Gen')

    def test_error_names_what_the_index_now_points_at(self, monkeypatch):
        self._names(monkeypatch, ['Built-in', 'BlackHole 2ch'])
        with pytest.raises(ValueError, match="now 'BlackHole 2ch'"):
            self._conn()._reresolve_device_index('soundcard', 1,
                                                 'Scarlett 2i2 4th Gen')

    def test_raises_when_the_index_is_off_the_end(self, monkeypatch):
        self._names(monkeypatch, ['Built-in'])
        with pytest.raises(ValueError, match='no longer connected'):
            self._conn()._reresolve_device_index('soundcard', 5, 'Scarlett 2i2 4th Gen')

    def test_duplicate_names_leave_the_index_alone(self, monkeypatch):
        """Two identical interfaces make the index the ONLY thing telling
        them apart, so second-guessing it would be a downgrade."""
        self._names(monkeypatch, ['Scarlett 2i2 4th Gen', 'Scarlett 2i2 4th Gen'])
        idx, note = self._conn()._reresolve_device_index('soundcard', 1,
                                                         'Scarlett 2i2 4th Gen')
        assert (idx, note) == (1, None)

    def test_no_expected_name_is_a_no_op(self, monkeypatch):
        """Older clients send no name; they must keep working."""
        self._names(monkeypatch, ['Built-in'])
        assert self._conn()._reresolve_device_index('soundcard', 3, None) == (3, None)
        assert self._conn()._reresolve_device_index('soundcard', 3, '') == (3, None)

    def test_mock_driver_is_left_alone(self, monkeypatch):
        assert self._conn()._reresolve_device_index('mock', 0, 'anything') == (0, None)

    def test_enumeration_failure_never_blocks_a_capture(self, monkeypatch):
        """Best-effort: a device list we cannot re-read is not a reason to
        refuse to record."""
        class ExplodingSd:
            @staticmethod
            def query_devices():
                raise RuntimeError('PortAudio unavailable')

        monkeypatch.setattr(serve_mod.streams, 'sd', ExplodingSd)
        assert self._conn()._reresolve_device_index(
            'soundcard', 1, 'Scarlett 2i2 4th Gen') == (1, None)

    def test_nidaq_devices_are_checked_too(self, monkeypatch):
        monkeypatch.setattr(serve_mod._ni_backend, 'enumerate_devices',
                            lambda: [{'name': 'Dev1'}, {'name': 'cDAQ1Mod1'}])
        idx, note = self._conn()._reresolve_device_index('nidaq', 0, 'cDAQ1Mod1')
        assert idx == 1
        assert 'moved' in note


# ---- live: cancel during a log (round 11) --------------------------------

def test_cancel_during_log_aborts():
    """A `cancel` sent mid-capture stops it, and `status/cancelled`
    arrives INSTEAD of `log_result` — no container frame either.

    Root cause this covers: the receive loop used to await the log
    inline, so the cancel frame was not even READ until the capture it
    was meant to interrupt had finished; and the capture itself had no
    cancellation point (one `time.sleep(stored_time)`).
    """
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 5.0, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)

                t0 = asyncio.get_running_loop().time()
                await _send(ws, type='log', duration=5.0, pretrigger=None,
                            test_name='cancel-me')
                await asyncio.sleep(0.5)
                await _send(ws, type='cancel')

                msg = await _recv_json(ws, timeout=5.0)
                elapsed = asyncio.get_running_loop().time() - t0
                assert msg['type'] == 'status', msg
                assert msg['event'] == 'cancelled', msg
                # Stopped early rather than running the 5 s out.
                assert elapsed < 3.0, elapsed

                # Nothing else follows: no log_result, no binary container.
                with pytest.raises(asyncio.TimeoutError):
                    await asyncio.wait_for(ws.recv(), timeout=1.0)

                # The connection is still healthy: a fresh log completes.
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            test_name='after-cancel')
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
                assert meta['testName'] == 'after-cancel'
                frame = await _recv_binary(ws, timeout=10.0)
                assert serve_mod.decode_header(frame)['msgType'] == \
                    serve_mod.MSG_CONTAINER
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_cancel_during_log_leaves_the_monitor_running():
    """Decision (round 11): cancelling a capture does not stop the
    oscilloscope — the operator cancelled a log, not the scope."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 5.0, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='start_monitor')
                await _recv_json(ws)                      # monitoring
                await _recv_binary(ws, timeout=5.0)       # a live frame

                await _send(ws, type='log', duration=5.0, pretrigger=None)
                await asyncio.sleep(0.3)
                await _send(ws, type='cancel')

                saw_cancelled = False
                for _ in range(200):
                    raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    if isinstance(raw, str):
                        msg = json.loads(raw)
                        assert msg.get('type') != 'log_result', msg
                        if msg.get('event') == 'cancelled':
                            saw_cancelled = True
                            break
                assert saw_cancelled
                # Monitor frames keep coming after the cancel.
                await _recv_binary(ws, timeout=5.0)
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_second_log_while_one_is_in_flight_is_refused():
    """One process-global recorder ⇒ one capture at a time."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 2.0, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=2.0, pretrigger=None)
                await asyncio.sleep(0.2)
                await _send(ws, type='log', duration=2.0, pretrigger=None)
                err = await _recv_json(ws, timeout=5.0)
                assert err['type'] == 'error'
                assert 'already in flight' in err['message']
                await _send(ws, type='cancel')
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_control_messages_are_answered_during_a_log():
    """The receive loop keeps reading while a capture runs — the
    property that makes cancel possible at all."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 3.0, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=3.0, pretrigger=None)
                await asyncio.sleep(0.2)
                await _send(ws, type='hello')
                cap = await _recv_json(ws, timeout=2.0)   # answered mid-log
                assert cap['type'] == 'capabilities'
                await _send(ws, type='cancel')
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_log_error_still_reported_from_the_background_task():
    """Errors raised inside the spawned log task must still produce the
    `error` frame the inline dispatch used to send."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                # pretrig_samples > chunk_size is rejected by log_data.
                await _send(ws, type='log', duration=0.1,
                            pretrigger={'samples': 5000})
                msg = await _recv_json(ws, timeout=10.0)
                if msg.get('event') == 'armed':
                    msg = await _recv_json(ws, timeout=10.0)
                assert msg['type'] == 'error'
                assert 'pretrig_samples' in msg['message']
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- capabilities: OS default devices (round 11) -------------------------

def test_capabilities_report_the_default_devices():
    """`default_input` / `default_output` name the OS default, or are
    null when there is none to report."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='hello')
                cap = await _recv_json(ws)
                assert 'default_input' in cap
                assert 'default_output' in cap
                sc = cap['devices']['soundcard']
                for key in ('default_input', 'default_output'):
                    entry = cap[key]
                    if entry is None:
                        continue      # legitimate: no PortAudio default
                    assert entry['driver'] == 'soundcard'
                    assert 0 <= entry['index'] < len(sc)
                    # Matches the enumeration it indexes into.
                    assert entry['name'] == sc[entry['index']]
                    assert 'hostapi' in entry
        finally:
            await _stop_server(task)
    run_async(scenario)


@pytest.mark.parametrize('driver', ['auto', 'mock'])
def test_capabilities_say_what_the_default_row_records_from(driver):
    """`default_driver` is the server's `--driver`: the app resolves its
    Default row through `default_input` only when a configure naming no
    device records from it (`auto`), not under `--driver mock`."""
    async def scenario():
        _server, task, port = await _start_server(default_driver=driver)
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='hello')
                cap = await _recv_json(ws)
                assert cap['default_driver'] == driver
        finally:
            await _stop_server(task)
    run_async(scenario)


class TestDefaultDeviceResolution:
    """Unit-level guards for `_default_soundcard_devices`, whose whole
    job is to answer "null" rather than guess when PortAudio is absent,
    reports the -1 sentinel, or names an index off the end of the list."""

    def test_none_when_sounddevice_is_absent(self, monkeypatch):
        monkeypatch.setattr(serve_mod.streams, 'sd', None)
        assert serve_mod._default_soundcard_devices() == (None, None)

    def test_none_for_the_minus_one_sentinel(self, monkeypatch):
        monkeypatch.setattr(serve_mod.streams, 'sd',
                            type('SD', (), {'default': type('D', (), {'device': [-1, -1]})})())
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_names',
                            lambda driver: ['Built-in', 'BlackHole 2ch'])
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_hostapis',
                            lambda driver: ['Core Audio', 'Core Audio'])
        assert serve_mod._default_soundcard_devices() == (None, None)

    def test_none_when_the_index_is_off_the_end(self, monkeypatch):
        monkeypatch.setattr(serve_mod.streams, 'sd',
                            type('SD', (), {'default': type('D', (), {'device': [7, 0]})})())
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_names',
                            lambda driver: ['Built-in'])
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_hostapis',
                            lambda driver: ['Core Audio'])
        din, dout = serve_mod._default_soundcard_devices()
        assert din is None
        assert dout == {'driver': 'soundcard', 'index': 0,
                        'name': 'Built-in', 'hostapi': 'Core Audio'}

    def test_reports_name_and_hostapi(self, monkeypatch):
        monkeypatch.setattr(serve_mod.streams, 'sd',
                            type('SD', (), {'default': type('D', (), {'device': [1, 0]})})())
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_names',
                            lambda driver: ['Speakers', 'U24XL with SPDIF I/O'])
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_hostapis',
                            lambda driver: ['Windows WASAPI', 'Windows WDM-KS'])
        din, _ = serve_mod._default_soundcard_devices()
        assert din == {'driver': 'soundcard', 'index': 1,
                       'name': 'U24XL with SPDIF I/O',
                       'hostapi': 'Windows WDM-KS'}

    def test_enumeration_failure_is_not_fatal(self, monkeypatch):
        def boom(driver):
            raise RuntimeError('PortAudio unavailable')
        monkeypatch.setattr(serve_mod.streams, 'sd',
                            type('SD', (), {'default': type('D', (), {'device': [0, 0]})})())
        monkeypatch.setattr(serve_mod.streams, 'enumerated_device_names', boom)
        assert serve_mod._default_soundcard_devices() == (None, None)


# ---- rates: the live stream after a decimating log (round 11) ------------

#: Settings for a capture that must be decimated: the mock publishes no
#: rate ladder, so the digital low-pass oversamples by an integer factor
#: (x3 under the 'lowest' strategy) and resamples back down — the same
#: rate swap a real interface makes when it steps a 10 kHz target up to
#: 16 kHz.
_DECIMATING_SETTINGS = {
    'channels': 1, 'fs': 1000, 'chunk_size': 100, 'num_chunks': 4,
    'viewed_time': None, 'lpf_on': True, 'oversample': 'lowest',
}


def _decimating_settings(**overrides):
    s = dict(_DECIMATING_SETTINGS)
    s.update(overrides)
    return s


def test_decimating_log_restores_the_configured_stream_rate():
    """`log_data` opens the stream at the CAPTURE rate and never puts it
    back, so the live scope was left reading an axis 3x out (4-12x with
    real hardware) until the next configure.

    Both halves are checked: the recorder's own rate, and the rate
    stamped on the monitor frames the client actually draws.
    """
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings=_decimating_settings(stored_time=0.2))
                status = await _recv_json(ws)
                assert status['fs'] == 1000

                await _send(ws, type='log', duration=0.2, pretrigger=None)
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result', meta
                await _recv_binary(ws, timeout=10.0)      # the container

                # (that the capture really did swap rates is pinned by
                # test_decimating_log_really_did_capture_at_another_rate)
                assert streams.REC is not None
                assert float(streams.REC.settings.fs) == 1000.0, (
                    'the live stream must be back on the configured rate')

                await _send(ws, type='start_monitor')
                await _recv_json(ws)                      # monitoring
                frame = await _recv_binary(ws, timeout=5.0)
                hdr = serve_mod.decode_header(frame)
                assert hdr['msgType'] == serve_mod.MSG_CHUNK
                assert hdr['fs'] == pytest.approx(1000.0)
                await _send(ws, type='stop_monitor')
        finally:
            await _stop_server(task)
    run_async(scenario)


def _log_and_record_opened_rates(monkeypatch, configure_settings, duration):
    """Log once and return the fs of every `start_stream` the log made.

    The spy is installed AFTER configure, so the list holds only what the
    capture itself opened: the capture rate, plus the restore when one
    was needed.
    """
    async def scenario():
        opened = []
        real_start = streams.start_stream

        def spy(settings):
            opened.append(float(settings.fs))
            return real_start(settings)

        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings=configure_settings)
                await _recv_json(ws)
                monkeypatch.setattr(streams, 'start_stream', spy)
                await _send(ws, type='log', duration=duration, pretrigger=None)
                await _recv_json(ws, timeout=10.0)
                await _recv_binary(ws, timeout=10.0)
                monkeypatch.setattr(streams, 'start_stream', real_start)
                return opened
        finally:
            await _stop_server(task)
    return run_async(scenario)


def test_decimating_log_really_did_capture_at_another_rate(monkeypatch):
    """Guard for the test above: if the capture stopped swapping rates,
    the restore assertion would pass vacuously."""
    opened = _log_and_record_opened_rates(
        monkeypatch, _decimating_settings(stored_time=0.2), 0.2)
    assert opened == [3000.0, 1000.0], (
        'expected an oversampled capture then a restore')


def test_plain_log_does_not_reopen_the_stream(monkeypatch):
    """The restore is conditional: no rate swap, no teardown. A log that
    captures at the configured rate must cost exactly the one
    `start_stream` it always did."""
    opened = _log_and_record_opened_rates(monkeypatch, {
        'channels': 1, 'fs': 8000, 'chunk_size': 1000, 'stored_time': 0.1,
        'num_chunks': 4, 'viewed_time': None,
    }, 0.1)
    assert opened == [8000.0]


def test_cancelled_decimating_log_still_restores_the_stream_rate():
    """Cancel is the path that most needs it: the monitor deliberately
    keeps running afterwards, so a stream left at the capture rate goes
    on drawing a wrong axis with no capture to explain it."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings=_decimating_settings(stored_time=5.0))
                await _recv_json(ws)
                await _send(ws, type='log', duration=5.0, pretrigger=None)
                await asyncio.sleep(0.5)
                await _send(ws, type='cancel')
                msg = await _recv_json(ws, timeout=10.0)
                assert msg['event'] == 'cancelled', msg
                assert streams.REC is not None
                assert float(streams.REC.settings.fs) == 1000.0
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_failed_log_still_restores_the_stream_rate(monkeypatch):
    """An error after the capture must not leave the rate swapped in
    either — the finally covers all three exits."""
    real_capture = serve_mod._capture_to_dvma

    def boom(settings, *a, **kw):
        # A real capture first (so the stream really is swapped onto the
        # oversampled rate), then fail the way a serialisation error
        # would.
        real_capture(settings, *a, **kw)
        raise RuntimeError('capture exploded')

    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings=_decimating_settings(stored_time=0.2))
                await _recv_json(ws)
                monkeypatch.setattr(serve_mod, '_capture_to_dvma', boom)
                await _send(ws, type='log', duration=0.2, pretrigger=None)
                err = await _recv_json(ws, timeout=10.0)
                assert err['type'] == 'error', err
                assert 'capture exploded' in err['message']
                assert float(streams.REC.settings.fs) == 1000.0
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_prompt_follow_up_log_after_a_decimating_log_is_not_refused(
        monkeypatch):
    """``log_result`` means the log cycle is COMPLETE — tail work included.

    The post-capture stream restore used to run AFTER the result was
    delivered, so a client that configured/logged again the moment it
    had the result raced the tail: the new ``log`` was refused as
    "already in flight", or a new ``configure`` collided with the
    restore's device reopen into a DAQmx property-conflict error (both
    seen live on NI hardware, 2026-08-18, where reopening a stream
    takes hundreds of ms — the mock's reopen is instant, so it is
    slowed here to hold the race window open).
    """
    real_start = streams.start_stream

    def slow_start(settings):
        time.sleep(0.3)
        return real_start(settings)

    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure',
                            settings=_decimating_settings(stored_time=0.2))
                await _recv_json(ws)
                monkeypatch.setattr(streams, 'start_stream', slow_start)
                await _send(ws, type='log', duration=0.2, pretrigger=None)
                first = await _recv_json(ws, timeout=10.0)
                assert first['type'] == 'log_result', first
                await _recv_binary(ws, timeout=10.0)      # the container
                # React instantly, the way a scripted client (or a quick
                # operator) does.
                await _send(ws, type='log', duration=0.2, pretrigger=None)
                second = await _recv_json(ws, timeout=10.0)
                assert second['type'] == 'log_result', second
                await _recv_binary(ws, timeout=10.0)
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---- rates: what `configure` claims the stream is doing (round 11) -------

def _configure_with_recorder_attrs(monkeypatch, **attrs):
    """Configure once against a recorder stamped with ``attrs``.

    The mock recorder carries neither `stream_fs` nor `clock_note` (only
    `streams.Recorder` sets them, and that needs a real device), so they
    are stamped on after `start_stream` returns — which is exactly when
    the real ones are written.
    """
    async def scenario():
        real_start = streams.start_stream

        def spy(settings):
            real_start(settings)
            for key, value in attrs.items():
                setattr(streams.REC, key, value)

        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                monkeypatch.setattr(streams, 'start_stream', spy)
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                status = await _recv_json(ws)
                monkeypatch.setattr(streams, 'start_stream', real_start)
                return status
        finally:
            await _stop_server(task)
    return run_async(scenario)


def test_configure_reports_the_stream_rate_not_the_request(monkeypatch):
    """`status/configured.fs` is what the client pins its monitor ring
    and its frequency axes to. On the soundcard path nothing mutates
    `settings.fs`, so the reply was a pure echo of the request; report
    what PortAudio actually opened instead."""
    status = _configure_with_recorder_attrs(monkeypatch, stream_fs=8533.333333)
    assert status['fs'] == pytest.approx(8533.333333)


def test_configure_echoes_the_request_when_the_stream_agrees(monkeypatch):
    status = _configure_with_recorder_attrs(monkeypatch, stream_fs=8000.0)
    assert status['fs'] == 8000
    assert 'deviceNote' not in status


def test_configure_forwards_the_clock_note(monkeypatch):
    """A device whose CLOCK could not be moved still DELIVERS the
    requested rate — the OS resamples into it — so this travels as a
    note, not as a different fs."""
    status = _configure_with_recorder_attrs(
        monkeypatch, clock_note='U24XL cannot run at 8000 Hz.')
    assert status['fs'] == 8000
    assert 'cannot run at 8000 Hz' in status['deviceNote']


class TestStreamFsReporting:
    """Unit-level rules for `_Connection._stream_fs`."""

    def _conn(self, fs):
        conn = serve_mod._Connection.__new__(serve_mod._Connection)
        conn.settings = type('S', (), {'fs': fs})()
        return conn

    def _rec(self, **attrs):
        return type('R', (), attrs)()

    def test_settings_stand_when_the_recorder_says_nothing(self):
        assert self._conn(8000)._stream_fs(self._rec()) == 8000.0

    def test_settings_stand_when_there_is_no_recorder(self):
        assert self._conn(8000)._stream_fs(None) == 8000.0

    def test_the_open_stream_wins_when_it_disagrees(self):
        assert self._conn(8000)._stream_fs(
            self._rec(stream_fs=8533.3)) == pytest.approx(8533.3)

    def test_the_rate_the_recorder_was_opened_with_is_the_fallback(self):
        """A stepped-up monitor (or an NI-coerced task) shows up here as
        a recorder whose own settings disagree with the request."""
        rec = self._rec(settings=type('S', (), {'fs': 8000})())
        assert self._conn(500)._stream_fs(rec) == 8000.0

    def test_portaudio_beats_the_rate_the_stream_was_asked_for(self):
        rec = self._rec(stream_fs=44100.0,
                        settings=type('S', (), {'fs': 48000})())
        assert self._conn(48000)._stream_fs(rec) == 44100.0

    def test_a_junk_value_never_replaces_the_request(self):
        for junk in (None, 0.0, 'forty-eight thousand'):
            assert self._conn(8000)._stream_fs(
                self._rec(stream_fs=junk)) == 8000.0


# ---- rates: a monitor stream the host API refuses to open ----------------

class _RateRefusingStart:
    """Stand-in for `streams.start_stream` on a device that will not run
    the requested rate.

    PortAudio raises ``Invalid sample rate [PaErrorCode -9997]`` at open
    time — measured live on BlackHole 2ch at 500 Hz, whose ladder floors
    at 8000 like the lab's ESI U24 XL. macOS resamples for some devices
    and refuses for others, so the refusal has to be survivable.
    """

    def __init__(self, real, runnable):
        self.real = real
        self.runnable = set(runnable)
        self.attempts = []

    def __call__(self, settings):
        self.attempts.append(float(settings.fs))
        if float(settings.fs) not in self.runnable:
            raise RuntimeError(
                'Error opening InputStream: Invalid sample rate '
                '[PaErrorCode -9997]')
        return self.real(settings)


def _refusing_server(monkeypatch, runnable=(8000.0, 16000.0, 48000.0)):
    fake = _RateRefusingStart(streams.start_stream, runnable)
    monkeypatch.setattr(streams, 'start_stream', fake)
    monkeypatch.setattr(streams, 'native_input_rates',
                        lambda s: [8000.0, 16000.0, 48000.0])
    return fake


def test_refused_monitor_rate_steps_up_instead_of_failing(monkeypatch):
    """500 Hz is a rate pydvma OFFERS (it decimates to reach it). If the
    refusal killed configure, the target would be unusable for logging
    too — configure is the gate."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            fake = _refusing_server(monkeypatch)
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 500, 'chunk_size': 50,
                    'stored_time': 0.2, 'num_chunks': 4, 'viewed_time': None,
                })
                status = await _recv_json(ws)
                assert status['type'] == 'status', status
                assert fake.attempts == [500.0, 8000.0]
                # The reply is honest about what the scope is doing...
                assert status['fs'] == 8000
                # ...and says why, in the operator's terms.
                note = status['deviceNote']
                assert '500 Hz is not a rate this device can run' in note
                assert 'live monitor runs at 8000 Hz' in note
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_a_stepped_up_monitor_still_logs_at_the_target_rate(monkeypatch):
    """The whole point: the scope runs at 8 kHz, the RECORD comes back
    at 500 Hz."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            _refusing_server(monkeypatch)
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 500, 'chunk_size': 50,
                    'stored_time': 0.2, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.2, pretrigger=None)
                meta = await _recv_json(ws, timeout=15.0)
                assert meta['type'] == 'log_result', meta
                assert meta['fs'] == 500
                frame = await _recv_binary(ws, timeout=15.0)
                ds = container.load(io.BytesIO(frame[serve_mod.HEADER_SIZE:]))
                td = ds.time_data_list[0]
                assert float(td.settings.fs) == 500.0
                assert float(td.settings.lpf_capture_fs) == 8000.0
                t = td.time_axis
                assert 1.0 / (t[1] - t[0]) == pytest.approx(500.0, rel=1e-6)
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_a_real_open_failure_is_still_an_error(monkeypatch):
    """The step-up is narrow. A device that is simply broken must say
    so, not get silently reopened at some other rate."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            def boom(settings):
                raise RuntimeError('Error opening InputStream: Device '
                                   'unavailable [PaErrorCode -9985]')
            monkeypatch.setattr(streams, 'start_stream', boom)
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 500, 'chunk_size': 50,
                    'stored_time': 0.2, 'num_chunks': 4, 'viewed_time': None,
                })
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'Device unavailable' in err['message']
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_a_refusal_with_no_higher_rate_is_still_an_error(monkeypatch):
    """Nothing to step up TO — the honest answer is the refusal."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            fake = _RateRefusingStart(streams.start_stream, runnable=())
            monkeypatch.setattr(streams, 'start_stream', fake)
            monkeypatch.setattr(streams, 'native_input_rates', lambda s: [])
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 500, 'chunk_size': 50,
                    'stored_time': 0.2, 'num_chunks': 4, 'viewed_time': None,
                })
                err = await _recv_json(ws)
                assert err['type'] == 'error'
                assert 'Invalid sample rate' in err['message']
                assert fake.attempts == [500.0]
        finally:
            await _stop_server(task)
    run_async(scenario)


class TestUnsupportedRateError:
    """`_is_unsupported_rate_error` decides whether a failed open gets a
    second chance, so it has to stay narrow."""

    @pytest.mark.parametrize('text', [
        'Error opening InputStream: Invalid sample rate [PaErrorCode -9997]',
        'invalid sample rate',
        'PaErrorCode -9997',
        # WDM-KS conflates rate and format refusals: an off-ladder RATE
        # comes back as a format error (measured live, Scarlett 2i2 asked
        # for 3 kHz, 2026-08-20). Safe to treat as a rate refusal — the
        # retry runs at a rate the device does support, so a genuine
        # format problem still fails there and propagates.
        'Error opening InputStream: Sample format not supported [PaErrorCode -9994]',
        'PaErrorCode -9994',
    ])
    def test_recognises_a_rate_refusal(self, text):
        assert serve_mod._is_unsupported_rate_error(RuntimeError(text))

    @pytest.mark.parametrize('text', [
        'Error opening InputStream: Device unavailable [PaErrorCode -9985]',
        'Invalid number of channels [PaErrorCode -9998]',
        'nidaqmx: resource reserved',
        '',
    ])
    def test_leaves_every_other_failure_alone(self, text):
        assert not serve_mod._is_unsupported_rate_error(RuntimeError(text))


# ---- live: session journal (stage 3) -------------------------------------
#
# Port-collision registry (this repo's convention for a hardcoded port a
# test actually dials -- cf. webui/e2e/engine-native.spec.ts's PORT/
# BLA_BRIDGE_PORT comment block): the adoption/pruning tests below name
# their fake ``pydvma-session-<port>.dvma`` files after ports in the
# 51111-54444 range specifically so `_adopt_previous_session`'s real
# `_port_is_live` probe dials them -- each site below claims its own
# number(s) so a future test picking a NEW port here knows which are
# already spoken for:
#   51111, 52222  test_startup_adopts_newest_previous_session_file
#   53001-53003   test_pruning_deletes_only_old_non_live_non_adopted_candidates
#   54111, 54444  test_adoption_skips_non_pk_candidate_and_falls_back_to_an_older_valid_one

def test_log_registers_capture_in_journal():
    """A completed ``log`` over ``/ws`` registers its ``.dvma`` bytes in
    the server's journal, readable back over a separate ``/engine``
    connection via ``journal_get`` (belt-and-braces crash recovery — see
    ``pydvma.journal``)."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None,
                            test_name='journal-capture')
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'
                await _recv_binary(ws, timeout=10.0)

            async with connect('ws://127.0.0.1:%d/engine' % port,
                               max_size=None) as eng:
                await eng.recv()  # greeting
                await eng.send(engine_host.encode_frame(
                    {'id': 1, 'op': 'journal_get', 'payload': {}}))
                reply = engine_host.decode_frame(await eng.recv())
                assert reply['ok'] is True
                captures = reply['result']['captures']
                assert len(captures) == 1
                ds = container.load(io.BytesIO(captures[0]))
                assert len(ds.time_data_list) == 1
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_engine_connection_can_set_and_get_journal():
    """Proves ``_handler`` actually passes ``self.journal`` through to
    ``engine_host.handle_connection`` for the real ``BridgeServer`` (not
    just the bare harness in ``tests/test_engine_host.py``)."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect('ws://127.0.0.1:%d/engine' % port,
                               max_size=None) as ws:
                await ws.recv()  # greeting
                await ws.send(engine_host.encode_frame(
                    {'id': 1, 'op': 'journal_set',
                     'payload': {'doc': b'HELLOWORLD'}}))
                reply = engine_host.decode_frame(await ws.recv())
                assert reply['ok'] is True

                await ws.send(engine_host.encode_frame(
                    {'id': 2, 'op': 'journal_get', 'payload': {}}))
                reply2 = engine_host.decode_frame(await ws.recv())
                assert reply2['ok'] is True
                assert reply2['result']['doc'] == b'HELLOWORLD'
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_spill_path_set_after_bind():
    """``run()`` only learns the REAL bound port after the listener is
    up (port 0 = ephemeral), so the spill path is set there, not in
    ``__init__``."""
    async def scenario():
        server, task, port = await _start_server()
        try:
            spill_path = server.journal.spill_path
            assert spill_path is not None
            assert Path(spill_path).name == 'pydvma-session-%d.dvma' % port
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_startup_adopts_newest_previous_session_file(tmp_path):
    """A real ``BridgeServer(session_dir=tmp_path)`` adopts the newest
    previous-run spill file it finds there at ``__init__`` time --
    end-to-end through the constructor, not the bare helper."""
    older = tmp_path / 'pydvma-session-51111.dvma'
    newer = tmp_path / 'pydvma-session-52222.dvma'
    older.write_bytes(b'PK' + b'OLDER-ZIP-ISH')
    newer.write_bytes(b'PK' + b'NEWER-ZIP-ISH')
    now = time.time()
    os.utime(older, (now - 100, now - 100))
    os.utime(newer, (now - 10, now - 10))

    server = serve_mod.BridgeServer(host='127.0.0.1', port=0,
                                    session_dir=tmp_path)
    assert server.journal.recovered() == b'PK' + b'NEWER-ZIP-ISH'
    assert server.recovered_session_path == newer


def test_adoption_skips_a_candidate_whose_port_is_still_live(tmp_path):
    """A spill file named after a port that answers a live TCP connect
    right now belongs to a STILL-RUNNING serve process, not a crash --
    it must never be adopted (or pruned), however new it is."""
    import socket as socket_module
    listener = socket_module.socket(socket_module.AF_INET,
                                    socket_module.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    try:
        live_port = listener.getsockname()[1]
        live = tmp_path / ('pydvma-session-%d.dvma' % live_port)
        live.write_bytes(b'PK' + b'LIVE-SESSION')

        journal = SessionJournal()
        adopted = serve_mod._adopt_previous_session(journal, directory=tmp_path)

        assert adopted is None
        assert journal.recovered() is None
        assert live.exists()  # never pruned either
    finally:
        listener.close()


def test_adoption_skips_non_pk_candidate_and_falls_back_to_an_older_valid_one(
        tmp_path):
    """A stray/corrupt file (no zip magic) must never be offered as a
    session -- the newest-first walk falls through to the next-newest
    candidate that actually starts ``b'PK'``."""
    newer_bad = tmp_path / 'pydvma-session-54444.dvma'
    older_good = tmp_path / 'pydvma-session-54111.dvma'
    newer_bad.write_bytes(b'NOT A ZIP FILE AT ALL')
    older_good.write_bytes(b'PK' + b'GOOD-SESSION')
    now = time.time()
    os.utime(older_good, (now - 100, now - 100))
    os.utime(newer_bad, (now - 10, now - 10))

    journal = SessionJournal()
    adopted = serve_mod._adopt_previous_session(journal, directory=tmp_path)

    assert adopted == older_good
    assert journal.recovered() == b'PK' + b'GOOD-SESSION'


def test_pruning_deletes_only_old_non_live_non_adopted_candidates(tmp_path):
    """Pruning must never touch the file it just adopted, and must leave
    alone anything inside the 7-day grace window -- only a genuinely
    stale, non-adopted candidate gets deleted."""
    newest = tmp_path / 'pydvma-session-53001.dvma'        # adopted
    recent_stale = tmp_path / 'pydvma-session-53002.dvma'  # not adopted, recent
    old_stale = tmp_path / 'pydvma-session-53003.dvma'     # not adopted, old -> pruned
    for p in (newest, recent_stale, old_stale):
        p.write_bytes(b'PK' + p.name.encode())

    now = time.time()
    os.utime(newest, (now, now))
    os.utime(recent_stale, (now - 3600, now - 3600))              # 1 hour old
    eight_days = 8 * 24 * 60 * 60
    os.utime(old_stale, (now - eight_days, now - eight_days))     # 8 days old

    journal = SessionJournal()
    adopted = serve_mod._adopt_previous_session(journal, directory=tmp_path)

    assert adopted == newest
    assert newest.exists()
    assert recent_stale.exists()
    assert not old_stale.exists()


# ---- "Default" device resolution (3C6 lab, 2026-09-04) --------------------
#
# `dvma.launch()` with no settings started the bridge with
# default_driver='mock', while the capability handshake labelled the UI's
# Default row with the OS default input — the Scarlett on the bench. A
# configure that named no device therefore recorded 100/200 Hz mock sines
# under a Focusrite label. 'auto' makes the two halves agree.

_FOCUSRITE_DEFAULT = {'driver': 'soundcard', 'index': 1,
                      'name': 'Analogue 1 + 2 (Focusrite USB A',
                      'hostapi': 'MME'}


def _fake_focusrite_enumeration(monkeypatch):
    """One interface listed by three host APIs, MME as the OS default."""
    from pydvma import devices as devices_mod
    group = 'analogue 1 + 2'
    monkeypatch.setattr(devices_mod, 'backend_map', lambda kind='input': {
        1: {'group': group, 'hostapi': 'MME', 'recommended': False,
            'is_alias': False, 'is_auxiliary': False, 'siblings': 3},
        6: {'group': group, 'hostapi': 'Windows DirectSound',
            'recommended': False, 'is_alias': False, 'is_auxiliary': False,
            'siblings': 3},
        12: {'group': group, 'hostapi': 'Windows WASAPI', 'recommended': True,
             'is_alias': False, 'is_auxiliary': False, 'siblings': 3},
    })
    names = [''] * 13
    names[1] = 'Analogue 1 + 2 (Focusrite USB A'
    names[6] = 'Analogue 1 + 2 (Focusrite USB Audio)'
    names[12] = 'Analogue 1 + 2 (Focusrite USB Audio)'
    monkeypatch.setattr(serve_mod.streams, 'enumerated_device_names',
                        lambda driver: names)
    monkeypatch.setattr(serve_mod, '_default_soundcard_devices',
                        lambda: (dict(_FOCUSRITE_DEFAULT), None))


def test_resolve_default_device_passes_explicit_drivers_through():
    assert serve_mod.resolve_default_device('mock') == ('mock', None, None)
    assert serve_mod.resolve_default_device('nidaq') == ('nidaq', None, None)
    assert serve_mod.resolve_default_device('soundcard') == ('soundcard', None, None)


def test_resolve_default_device_auto_without_a_soundcard_is_mock(monkeypatch):
    monkeypatch.setattr(serve_mod, '_default_soundcard_devices',
                        lambda: (None, None))
    driver, index, note = serve_mod.resolve_default_device('auto')
    assert (driver, index) == ('mock', None)
    assert 'mock' in note


def test_resolve_default_device_auto_moves_onto_the_recommended_backend(monkeypatch):
    """The OS default is the MME twin (16-bit, silent resampling); the
    capture should run on the recommended backend of the same box."""
    _fake_focusrite_enumeration(monkeypatch)
    driver, index, note = serve_mod.resolve_default_device('auto')
    assert (driver, index) == ('soundcard', 12)
    assert 'Windows WASAPI' in note
    assert 'Focusrite USB Audio' in note


def test_preferred_twin_keeps_an_already_recommended_default(monkeypatch):
    from pydvma import devices as devices_mod
    monkeypatch.setattr(devices_mod, 'backend_map', lambda kind='input': {
        3: {'group': 'g', 'hostapi': 'Core Audio', 'recommended': True,
            'is_alias': False, 'is_auxiliary': False, 'siblings': 1}})
    default = {'driver': 'soundcard', 'index': 3, 'name': 'Scarlett 2i2',
               'hostapi': 'Core Audio'}
    assert serve_mod._preferred_twin(default) == default
    assert serve_mod._preferred_twin(None) is None


def _start_mock_recorder(seen):
    """A `streams.start_stream` stand-in: record what the bridge asked
    for, then serve the mock recorder so configure can complete."""
    def fake_start(settings):
        seen['driver'] = settings.device_driver
        seen['index'] = settings.device_index
        seen['name'] = getattr(settings, 'device_name', None)
        streams.REC_MOCK = streams.MockRecorder(settings)
        streams.REC_MOCK.init_stream(settings)
        streams.REC = streams.REC_MOCK
    return fake_start


def _configure_without_a_device(monkeypatch, seen, **server_kwargs):
    monkeypatch.setattr(streams, 'start_stream', _start_mock_recorder(seen))

    async def scenario():
        _server, task, port = await _start_server(**server_kwargs)
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 1, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                return await _recv_json(ws)
        finally:
            await _stop_server(task)
    return run_async(scenario)


def test_configure_without_a_device_records_from_the_auto_default(monkeypatch):
    """The regression itself: no device named, server on 'auto', a
    soundcard is the OS default → the capture is a soundcard capture on
    that interface's recommended backend, and the reply says so."""
    _fake_focusrite_enumeration(monkeypatch)

    class FakeSd:  # only its presence matters: the "[soundcard] extra" guard
        pass
    monkeypatch.setattr(serve_mod.streams, 'sd', FakeSd)
    seen = {}
    status = _configure_without_a_device(monkeypatch, seen, default_driver='auto')
    assert status['type'] == 'status' and status['event'] == 'configured'
    assert status['driver'] == 'soundcard'
    assert (seen['driver'], seen['index']) == ('soundcard', 12)
    # The capture records WHICH interface the server opened, so the app's
    # carried calibration (filed under the device name) finds it: the
    # Default row sends no name of its own.
    assert seen['name'] == 'Analogue 1 + 2 (Focusrite USB Audio)'
    assert 'Windows WASAPI' in status['deviceNote']


def test_configure_without_a_device_and_no_soundcard_stays_mock(monkeypatch):
    monkeypatch.setattr(serve_mod, '_default_soundcard_devices',
                        lambda: (None, None))
    seen = {}
    status = _configure_without_a_device(monkeypatch, seen, default_driver='auto')
    assert status['event'] == 'configured'
    assert status['driver'] == 'mock'
    assert seen['driver'] == 'mock'
    assert 'mock' in status['deviceNote']


def test_configure_with_an_explicit_default_driver_is_unchanged(monkeypatch):
    """`--driver mock` (what every e2e spawn passes) keeps its meaning:
    no device named → the mock generator, no note about defaults."""
    _fake_focusrite_enumeration(monkeypatch)
    seen = {}
    status = _configure_without_a_device(monkeypatch, seen, default_driver='mock')
    assert status['driver'] == 'mock'
    assert seen['driver'] == 'mock'
    assert 'deviceNote' not in status


def test_log_with_silent_dropouts_sends_integrity_warning(monkeypatch):
    """The twin of the dropped-input toast for gaps the host never
    flagged: stretches of exact digital silence inside the capture (a USB
    audio driver zero-filling lost packets; measured on a 2i2, 2026-09-04,
    with PortAudio's overflow flag never set). Simulated at the
    `_capture_to_dvma` seam like the overflow test above."""
    real_capture = serve_mod._capture_to_dvma

    def gappy_capture(settings, test_name, output=None, cancel_event=None):
        out = real_capture(settings, test_name, output, cancel_event)
        serve_mod.acquisition.LAST_CAPTURE_DROPOUTS = (2, 0.19)
        return out

    monkeypatch.setattr(serve_mod, '_capture_to_dvma', gappy_capture)

    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None)
                warn = await _recv_json(ws, timeout=10.0)
                assert warn['type'] == 'warning'
                assert '2 stretch(es)' in warn['message']
                assert '190 ms' in warn['message']
                assert 'USB' in warn['message']
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'   # data still delivered
        finally:
            await _stop_server(task)
    try:
        run_async(scenario)
    finally:
        serve_mod.acquisition.LAST_CAPTURE_DROPOUTS = (0, 0.0)


def test_log_with_an_input_health_issue_sends_a_warning(monkeypatch):
    """A dead input (an unplugged optical run, phantom power off) is a
    pinned toast: one `warning` frame listing every issue, before the data.
    Simulated at the `_capture_to_dvma` seam like the dropout test above."""
    real_capture = serve_mod._capture_to_dvma

    def unhealthy_capture(settings, test_name, output=None, cancel_event=None):
        out = real_capture(settings, test_name, output, cancel_event)
        serve_mod.acquisition.LAST_CAPTURE_INPUT_HEALTH = [
            {'channel': 4, 'channels': list(range(4, 20)), 'kind': 'optical_silent',
             'message': 'channels 5-20 are optical (ADAT) inputs with nothing connected'},
            {'channel': 0, 'channels': [0], 'kind': 'no_signal',
             'message': "channel 1 is at the interface's own noise floor"},
        ]
        return out

    monkeypatch.setattr(serve_mod, '_capture_to_dvma', unhealthy_capture)

    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect(_ws_url(port)) as ws:
                await _send(ws, type='configure', settings={
                    'channels': 2, 'fs': 8000, 'chunk_size': 1000,
                    'stored_time': 0.1, 'num_chunks': 4, 'viewed_time': None,
                })
                await _recv_json(ws)
                await _send(ws, type='log', duration=0.1, pretrigger=None)
                warn = await _recv_json(ws, timeout=10.0)
                assert warn['type'] == 'warning'
                assert warn['message'] == (
                    'input health: channels 5-20 are optical (ADAT) inputs with '
                    "nothing connected; channel 1 is at the interface's own noise floor")
                meta = await _recv_json(ws, timeout=10.0)
                assert meta['type'] == 'log_result'   # data still delivered
        finally:
            await _stop_server(task)
    try:
        run_async(scenario)
    finally:
        serve_mod.acquisition.LAST_CAPTURE_INPUT_HEALTH = []


# ---- monitor: ship what the recorder DELIVERED, not a wall-clock guess ----
#
# 3C6 lab, 2026-09-10: a 2i2 whose USB link stalled and burst made the
# app's scope show its right half frozen while the left half scrolled —
# the bridge estimated the new-sample count from elapsed time and
# re-shipped the same newest stretch tick after tick. Hardware recorders
# now count the frames they write into the scope ring; the monitor ships
# exactly that, and says so when nothing arrives for MONITOR_STALL_S.

import types as _types


class _CountingRecorder:
    """A stand-in with the hardware recorders' `osc_samples_seen` count,
    whose window the test fills with a sample index so every shipped
    frame can be checked for exact tiling."""

    def __init__(self, fs=8000.0, n=4000, channels=2):
        self.settings = _types.SimpleNamespace(fs=fs)
        self._win = np.zeros((n, channels), dtype=float)
        self.osc_samples_seen = 0

    @property
    def osc_time_data(self):
        return self._win.copy()

    def deliver(self, k):
        idx = np.arange(self.osc_samples_seen, self.osc_samples_seen + k, dtype=float)
        self._win = np.roll(self._win, -k, axis=0)
        self._win[-k:, :] = idx[:, None]
        self.osc_samples_seen += k

    def end_stream(self):
        pass


async def _monitor_on_counting_recorder(ws, rec):
    await _send(ws, type='configure', settings={
        'channels': 2, 'fs': 8000, 'chunk_size': 1000,
        'num_chunks': 4, 'viewed_time': None,
    })
    await _recv_json(ws)                      # configured (mock)
    streams.REC = rec                         # the loop reads streams.REC each tick
    await _send(ws, type='start_monitor')
    await _recv_json(ws)                      # monitoring


def test_monitor_ships_exactly_the_samples_a_counting_recorder_delivered():
    async def scenario():
        _server, task, port = await _start_server()
        saved = streams.REC
        try:
            async with connect(_ws_url(port)) as ws:
                rec = _CountingRecorder()
                await _monitor_on_counting_recorder(ws, rec)
                await asyncio.sleep(0.2)          # bound, nothing delivered: silence
                rec.deliver(700)
                frame = await _recv_binary(ws, timeout=2.0)
                hdr = serve_mod.decode_header(frame)
                assert hdr['nSamples'] == 700
                payload = np.frombuffer(frame[serve_mod.HEADER_SIZE:], dtype='<f4').reshape(700, 2)
                np.testing.assert_array_equal(payload[:, 0], np.arange(700))
                rec.deliver(300)
                rec.deliver(500)
                got, first = 0, None
                while got < 800:
                    frame = await _recv_binary(ws, timeout=2.0)
                    n = serve_mod.decode_header(frame)['nSamples']
                    payload = np.frombuffer(frame[serve_mod.HEADER_SIZE:], dtype='<f4').reshape(n, 2)
                    if first is None:
                        first = payload[0, 0]
                    got += n
                assert got == 800 and first == 700      # tiles on exactly, no re-shipped tail
                with pytest.raises(TimeoutError):        # nothing delivered → nothing shipped
                    await _recv_binary(ws, timeout=0.3)
                await _send(ws, type='stop_monitor')
        finally:
            streams.REC = saved
            await _stop_server(task)
    run_async(scenario)


def test_monitor_reports_a_stalled_counting_recorder_once(monkeypatch):
    monkeypatch.setattr(serve_mod, 'MONITOR_STALL_S', 0.25)

    async def scenario():
        _server, task, port = await _start_server()
        saved = streams.REC
        try:
            async with connect(_ws_url(port)) as ws:
                rec = _CountingRecorder()
                await _monitor_on_counting_recorder(ws, rec)
                rec.deliver(100)
                assert serve_mod.decode_header(await _recv_binary(ws, timeout=2.0))['nSamples'] == 100
                msg = await _recv_json(ws, timeout=3.0)
                assert msg['type'] == 'warning'
                assert 'stalled' in msg['message'] and 'no samples' in msg['message']
                with pytest.raises(TimeoutError):        # said once per stall
                    await _recv_json(ws, timeout=0.6)
                rec.deliver(50)                           # flow resumes: frames again
                assert serve_mod.decode_header(await _recv_binary(ws, timeout=2.0))['nSamples'] == 50
                await _send(ws, type='stop_monitor')
        finally:
            streams.REC = saved
            await _stop_server(task)
    run_async(scenario)


def test_osc_snapshot_reads_count_and_window_consistently():
    rec = _CountingRecorder()
    rec.deliver(40)
    osc, seen = serve_mod._osc_snapshot(rec)
    assert seen == 40 and osc.dtype == np.dtype('<f4') and osc.shape == (4000, 2)
    np.testing.assert_array_equal(osc[-40:, 0], np.arange(40))
    mock = streams.MockRecorder(dvma.MySettings(device_driver='mock', channels=2, fs=8000,
                                                chunk_size=100, num_chunks=4, stored_time=0.1))
    osc, seen = serve_mod._osc_snapshot(mock)
    assert seen is None and osc.shape[0] == mock.osc_time_data.shape[0]


class TestInputScaleFields:
    """`configured.inputVmax` — the rail the client's level meters divide by.

    The bug it fixes: the web logger judged peak levels against a
    hard-coded 1.0, which is right for a normalised soundcard stream and
    wrong for an NI AI task, whose samples are VOLTS over ``±VmaxNI``.
    A healthy 3 V reading on a ±5 V rail therefore pegged every bar and
    latched CLIP (3C6 lab, USB NI card, 2026-09).
    """

    def test_ni_reports_its_configured_rail_in_volts(self):
        settings = options.MySettings(device_driver='nidaq', VmaxNI=5)
        out = serve_mod._input_scale_fields(settings)
        assert out['inputVmax'] == 5.0 and out['inputVmaxIsVolts'] is True

    def test_ni_follows_the_rail_the_user_set(self):
        settings = options.MySettings(device_driver='nidaq', VmaxNI=10)
        assert serve_mod._input_scale_fields(settings)['inputVmax'] == 10.0

    def test_an_uncalibrated_soundcard_is_a_bare_full_scale_fraction(self):
        settings = options.MySettings(device_driver='soundcard')
        out = serve_mod._input_scale_fields(settings)
        assert out['inputVmax'] == 1.0 and out['inputVmaxIsVolts'] is False

    def test_a_calibrated_jack_reports_volts(self):
        """VmaxSC off its 1.0 default IS the statement that the readings
        are volts — the same convention `MySettings.input_vmax` uses."""
        settings = options.MySettings(device_driver='soundcard', VmaxSC=13.8)
        out = serve_mod._input_scale_fields(settings)
        assert out['inputVmax'] == 13.8 and out['inputVmaxIsVolts'] is True

    def test_per_channel_rails_are_reported_not_dropped(self):
        settings = options.MySettings(device_driver='soundcard', channels=4,
                                      VmaxSC=[0.0082, 0.0082, 1.0, 1.0])
        out = serve_mod._input_scale_fields(settings)
        assert out['inputVmaxChannels'] == [0.0082, 0.0082, 1.0, 1.0]
        assert out['inputVmaxIsVoltsChannels'] == [True, True, False, False]
        assert out['inputVmax'] == 1.0
        assert out['inputVmaxIsVolts'] is False

    def test_the_mock_driver_is_normalised(self):
        settings = options.MySettings(device_driver='mock')
        assert serve_mod._input_scale_fields(settings)['inputVmaxIsVolts'] is False

    def test_a_settings_object_that_cannot_answer_is_skipped(self):
        """Guarded: the client keeps its 1.0 default rather than the
        handshake failing over a capability field."""
        assert serve_mod._input_scale_fields(object()) == {}

    def test_a_nonsense_rail_is_skipped(self):
        settings = options.MySettings(device_driver='nidaq', VmaxNI=5)
        settings.VmaxNI = 0.0
        assert serve_mod._input_scale_fields(settings) == {}


def test_configure_reports_the_input_rail(monkeypatch):
    """End-to-end: the field really rides the `configured` reply."""
    _fake_focusrite_enumeration(monkeypatch)
    seen = {}
    status = _configure_without_a_device(monkeypatch, seen, default_driver='mock')
    assert status['inputVmax'] == 1.0
    assert status['inputVmaxIsVolts'] is False


# ---- long recordings (Task 11): per-path inbound caps, no ws compression --

def test_inbound_frame_caps_are_per_path():
    """``/ws`` keeps its 256 MiB inbound cap (it is reachable cross-origin
    by design); ``/engine`` gets its own 4 GiB one, because whole-capture
    calc payloads and whole-document journal/save frames for a 5 minute
    multi-channel recording are far past 256 MiB. Before Task 11 one cap
    covered both, and an /engine frame over it closed the socket (1009),
    killing the calc and every later one."""
    assert serve_mod.WS_MAX_MESSAGE_BYTES == 256 * 1024 * 1024
    assert serve_mod.ENGINE_MAX_MESSAGE_BYTES == 4 * 1024 ** 3


def test_engine_accepts_a_frame_over_the_ws_cap_and_ws_still_refuses_it(monkeypatch):
    """Enforced per path at the handshake: the same over-``/ws``-cap frame
    is answered on ``/engine`` and closes ``/ws`` with 1009. Caps shrunk
    so the test moves megabytes, not gigabytes."""
    from websockets.exceptions import ConnectionClosed
    monkeypatch.setattr(serve_mod, 'WS_MAX_MESSAGE_BYTES', 1024 * 1024)
    monkeypatch.setattr(serve_mod, 'ENGINE_MAX_MESSAGE_BYTES', 8 * 1024 * 1024)
    doc = b'PK' + bytes(3 * 1024 * 1024)

    async def scenario():
        _server, task, port = await _start_server()
        try:
            async with connect('ws://127.0.0.1:%d/engine' % port,
                               max_size=None) as eng:
                await eng.recv()  # greeting
                await eng.send(engine_host.encode_frame(
                    {'id': 1, 'op': 'journal_set', 'payload': {'doc': doc}}))
                reply = engine_host.decode_frame(
                    await asyncio.wait_for(eng.recv(), 10))
                assert reply['ok'] is True
                await eng.send(engine_host.encode_frame(
                    {'id': 2, 'op': 'journal_get', 'payload': {}}))
                reply = engine_host.decode_frame(
                    await asyncio.wait_for(eng.recv(), 10))
                assert reply['result']['doc'] == doc

            # Over each path's own cap the server closes with 1009. (No
            # `async with` here: websockets' client close after a server
            # abort trips over its own closed transport.)
            for url, frame in (
                    ('ws://127.0.0.1:%d/engine' % port, engine_host.encode_frame(
                        {'id': 3, 'op': 'journal_set',
                         'payload': {'doc': bytes(9 * 1024 * 1024)}})),
                    (_ws_url(port), doc)):
                ws = await connect(url, max_size=None)
                if url.endswith('/engine'):
                    await ws.recv()  # greeting
                await ws.send(frame)
                with pytest.raises(ConnectionClosed) as info:
                    await asyncio.wait_for(ws.recv(), 10)
                assert info.value.rcvd is not None
                assert info.value.rcvd.code == 1009
        finally:
            await _stop_server(task)
    run_async(scenario)


def test_websockets_are_served_without_permessage_deflate():
    """The server declines permessage-deflate on both paths. A browser
    offers it, and with it every capture container and calc payload was
    zlib-compressed ON THE SERVE EVENT LOOP: measured 4.6 s for a 200 MB
    frame against 0.1 s plain (Task 11), freezing the live scope and every
    other connection for the duration, for a few percent on float data."""
    async def scenario():
        _server, task, port = await _start_server()
        try:
            for path in ('/ws', '/engine'):
                async with connect('ws://127.0.0.1:%d%s' % (port, path)) as ws:
                    assert ws.protocol.extensions == []
        finally:
            await _stop_server(task)
    run_async(scenario)


# ---------------------------------------------------------------------------
# The beta switch: --beta opens the app with its hidden stages listed.
# ---------------------------------------------------------------------------

def test_app_url_adds_the_beta_switch_only_when_asked():
    assert serve_mod.app_url('http://127.0.0.1:8765/') == 'http://127.0.0.1:8765/'
    assert (serve_mod.app_url('http://127.0.0.1:8765/', beta=True)
            == 'http://127.0.0.1:8765/?beta=1')


def test_beta_flag_is_off_unless_given():
    assert serve_mod.build_arg_parser().parse_args([]).beta is False
    assert serve_mod.build_arg_parser().parse_args(['--beta']).beta is True
