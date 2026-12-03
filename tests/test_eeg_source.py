"""Tests for EEG source selection, the simulator and the serial reader."""

import time

from eegkit.source import EEGState, SerialSource, SimulatedSource, make_source
from eegkit.thinkgear import ThinkGearParser, build_packet


class FixedRng:
    def __init__(self, value=0.0):
        self.value = value

    def uniform(self, low, high):
        return self.value


class FakeSerial:
    def __init__(self):
        self.chunks = [build_packet(bytes([0x04, 71]))]
        self.closed = False

    def read(self, size=1):
        if self.chunks:
            return self.chunks.pop(0)
        raise RuntimeError("device disconnected")

    def close(self):
        self.closed = True


def test_make_source_matrix():
    assert isinstance(make_source({"EEG_SIM": "1", "EEG_PORT": "COM5"}), SimulatedSource)
    assert isinstance(make_source({}), SimulatedSource)
    assert isinstance(make_source({"EEG_PORT": "   "}), SimulatedSource)

    serial_source = make_source({"EEG_PORT": "COM5"})
    assert isinstance(serial_source, SerialSource)
    assert serial_source.port == "COM5"
    assert isinstance(
        make_source({"EEG_SIM": "0", "EEG_PORT": "/dev/rfcomm0"}), SerialSource
    )


def test_simulated_source_emits_one_value_per_period():
    now = [0.0]
    source = SimulatedSource(clock=lambda: now[0], rng=FixedRng(), period_s=1.0)

    first = source.latest()
    assert first == EEGState(
        attention=50.0,
        poor_signal=0,
        connected=True,
        simulated=True,
        updated_at=0.0,
    )
    now[0] = 0.99
    assert source.latest() == first

    now[0] = 1.0
    second = source.latest()
    assert second.attention != first.attention
    assert second.updated_at == 1.0
    assert second.connected is True
    assert second.simulated is True
    assert 0.0 <= second.attention <= 100.0


def test_simulated_source_manual_step_is_capped_at_25():
    now = [0.0]
    source = SimulatedSource(clock=lambda: now[0], rng=FixedRng(), period_s=1.0)
    start = source.latest().attention

    source.set_manual(100.0)
    now[0] = 1.0
    assert source.latest().attention == min(start + 25.0, 100.0)

    now[0] = 2.0
    assert source.latest().attention == 100.0
    now[0] = 3.0
    assert source.latest().attention == 100.0


def test_simulated_source_returns_to_automatic():
    now = [0.0]
    auto = SimulatedSource(clock=lambda: now[0], rng=FixedRng(), period_s=1.0)
    manual = SimulatedSource(clock=lambda: now[0], rng=FixedRng(), period_s=1.0)

    for step in range(4):
        now[0] = float(step)
        auto.latest()
        manual.latest()

    manual.set_manual(100.0)
    now[0] = 4.0
    auto.latest()
    manual.latest()

    manual.set_manual(None)
    now[0] = 5.0
    assert manual.latest().attention == auto.latest().attention


def test_simulated_start_stop_are_noops():
    source = SimulatedSource(clock=lambda: 0.0, rng=FixedRng())

    assert source.start() is None
    assert source.stop() is None
    assert source.latest().simulated is True


def test_serial_source_latest_before_start_is_disconnected():
    state = SerialSource("FAKE").latest()

    assert state.attention is None
    assert state.poor_signal is None
    assert state.connected is False
    assert state.simulated is False


def test_serial_source_reports_attention_then_disconnect_and_stops():
    opened = []

    def opener(port, baud):
        serial_obj = FakeSerial()
        opened.append((port, baud, serial_obj))
        return serial_obj

    source = SerialSource("FAKE", opener=opener)
    source.start()
    try:
        deadline = time.monotonic() + 3.0
        state = source.latest()
        while time.monotonic() < deadline:
            state = source.latest()
            if state.attention == 71 and not state.connected:
                break
            time.sleep(0.01)

        assert state.attention == 71
        assert state.poor_signal is None
        assert state.connected is False
        assert state.simulated is False
    finally:
        source.stop()

    assert opened[0][:2] == ("FAKE", 57600)
    assert opened[0][2].closed is True


def test_serial_source_raw_only_packets_do_not_bump_updated_at():
    source = SerialSource("FAKE")
    attention, raw = ThinkGearParser().feed(
        build_packet(bytes([0x04, 60])) + build_packet(bytes([0x80, 2, 0x01, 0x02]))
    )

    source._store(attention)
    first = source.latest().updated_at
    time.sleep(0.01)
    source._store(raw)

    assert raw.attention is None and raw.raw == [0x0102]
    assert source.latest().updated_at == first
    assert source.latest().attention == 60


def test_serial_source_latest_never_raises_and_stop_is_idempotent():
    def opener(port, baud):
        raise OSError("no port")

    source = SerialSource("FAKE", opener=opener)
    source.start()
    try:
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            state = source.latest()
            assert isinstance(state, EEGState)
            if not state.connected:
                break
            time.sleep(0.01)
    finally:
        source.stop()
        source.stop()
