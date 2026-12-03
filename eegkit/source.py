"""EEG sources: a simulated device or ThinkGear over a Bluetooth serial port."""

import math
import os
import random
import threading
import time
from dataclasses import dataclass
from typing import Any, Mapping

from eegkit.thinkgear import Reading, ThinkGearParser


@dataclass(frozen=True)
class EEGState:
    attention: float | None
    poor_signal: int | None
    connected: bool
    simulated: bool
    updated_at: float


class SerialSource:
    """Reads ThinkGear packets on a daemon thread, retrying after failures."""

    def __init__(self, port: str, baud: int = 57600, opener=None) -> None:
        self.port = port
        self.baud = baud
        self._opener = opener
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._serial: Any = None
        self._attention: float | None = None
        self._poor_signal: int | None = None
        self._connected = False
        self._updated_at = 0.0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def latest(self) -> EEGState:
        try:
            with self._lock:
                return EEGState(
                    attention=self._attention,
                    poor_signal=self._poor_signal,
                    connected=self._connected,
                    simulated=False,
                    updated_at=self._updated_at,
                )
        except Exception:
            return EEGState(None, None, False, False, 0.0)

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=2.0)
        self._close_serial()
        with self._lock:
            self._connected = False

    def _run(self) -> None:
        while not self._stop_event.is_set():
            device = None
            try:
                if self._opener is not None:
                    device = self._opener(self.port, self.baud)
                else:
                    import serial

                    device = serial.Serial(self.port, self.baud, timeout=1)
                with self._lock:
                    self._serial = device
                    self._connected = True
                    self._updated_at = time.monotonic()
                parser = ThinkGearParser()
                while not self._stop_event.is_set():
                    chunk = device.read(1024)
                    if chunk:
                        for reading in parser.feed(bytes(chunk)):
                            self._store(reading)
            except Exception:
                pass
            finally:
                self._close_serial()
                with self._lock:
                    self._connected = False
            if self._stop_event.is_set():
                break
            self._stop_event.wait(2.0)

    def _store(self, reading: Reading) -> None:
        # Raw-wave packets arrive ~512 times per second; only the ~1 Hz
        # attention / signal-quality packets count as a new state.
        if reading.attention is None and reading.poor_signal is None:
            return
        with self._lock:
            if reading.attention is not None:
                self._attention = float(reading.attention)
            if reading.poor_signal is not None:
                self._poor_signal = reading.poor_signal
            self._updated_at = time.monotonic()

    def _close_serial(self) -> None:
        with self._lock:
            device = self._serial
            self._serial = None
        if device is not None:
            try:
                device.close()
            except Exception:
                pass


class SimulatedSource:
    """On-demand simulated device; one new value per period, no thread."""

    def __init__(
        self, clock=time.monotonic, rng=None, period_s: float = 1.0
    ) -> None:
        self.clock = clock
        self.rng = random.Random() if rng is None else rng
        self.period_s = float(period_s)
        self._manual: float | None = None
        self._attention = 50.0
        self._period: int | None = None
        self._origin = 0

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def set_manual(self, value: float | None) -> None:
        self._manual = None if value is None else float(value)

    def latest(self) -> EEGState:
        period = int(self.clock() // self.period_s)
        if self._period is None:
            self._period = period
            self._origin = period
        elif period > self._period:
            for step in range(self._period + 1, period + 1):
                self._attention = self._next_attention(step - self._origin)
            self._period = period
        return EEGState(
            attention=self._attention,
            poor_signal=0,
            connected=True,
            simulated=True,
            updated_at=period * self.period_s,
        )

    def _next_attention(self, offset: int) -> float:
        if self._manual is None:
            base = 57.5 + 32.5 * math.sin(offset * 2.0 * math.pi / 60.0)
            noise = self.rng.uniform(-2.0, 2.0)
            return min(90.0, max(25.0, base + noise))
        step = min(25.0, max(-25.0, self._manual - self._attention))
        return min(100.0, max(0.0, self._attention + step))


def make_source(
    environ: Mapping[str, str] | None = None,
) -> SerialSource | SimulatedSource:
    """Choose the configured EEG source; fall back to simulation."""
    env = os.environ if environ is None else environ
    if env.get("EEG_SIM") == "1":
        return SimulatedSource()
    port = env.get("EEG_PORT", "")
    if port and port.strip():
        return SerialSource(port.strip())
    return SimulatedSource()
