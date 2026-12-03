import threading
import time

from handkit.tracker import HandFrame
from handkit.worker import TrackerThread


class FakeTracker:
    def __init__(self, frames=None, opened=True):
        self.frames = list(frames or [])
        self.opened = opened
        self.read_calls = 0
        self.close_calls = 0
        self.thread = None
        self.read_started = threading.Event()
        self.second_read = threading.Event()

    def open(self):
        return self.opened

    def read(self):
        self.read_calls += 1
        self.thread = threading.current_thread()
        self.read_started.set()
        if self.read_calls >= 2:
            self.second_read.set()
        if not self.frames:
            return HandFrame(None, None)
        index = min(self.read_calls - 1, len(self.frames) - 1)
        return self.frames[index]

    def close(self):
        self.close_calls += 1


def wait_until(predicate, timeout=1.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.001)
    return predicate()


def test_latest_is_empty_before_first_frame():
    worker = TrackerThread(FakeTracker())

    frame = worker.latest()

    assert isinstance(frame, HandFrame)
    assert frame.landmarks is None
    assert frame.rgb is None


def test_start_false_does_not_start_a_thread():
    tracker = FakeTracker(opened=False)
    worker = TrackerThread(tracker)

    assert worker.start() is False
    assert tracker.read_started.wait(0.2) is False
    assert tracker.read_calls == 0


def test_frames_appear_in_latest_from_a_daemon_thread():
    expected = HandFrame([(0.3, 0.4)], None)
    tracker = FakeTracker(frames=[expected])
    worker = TrackerThread(tracker)

    assert worker.start() is True
    assert wait_until(lambda: worker.latest() is expected)
    assert tracker.thread is not None
    assert tracker.thread is not threading.current_thread()
    assert tracker.thread.daemon is True

    worker.stop()


def test_loop_keeps_reading_until_stopped():
    tracker = FakeTracker(frames=[HandFrame(None, None)])
    worker = TrackerThread(tracker)

    assert worker.start() is True
    assert tracker.second_read.wait(1.0) is True
    worker.stop()
    calls_after_stop = tracker.read_calls

    time.sleep(0.02)

    assert tracker.read_calls == calls_after_stop


def test_stop_closes_once_and_is_idempotent():
    tracker = FakeTracker()
    worker = TrackerThread(tracker)
    assert worker.start() is True
    assert tracker.read_started.wait(1.0) is True

    worker.stop()
    worker.stop()

    assert tracker.close_calls == 1


def test_stop_without_start_is_safe():
    tracker = FakeTracker()
    worker = TrackerThread(tracker)

    worker.stop()
    worker.stop()

    assert tracker.close_calls == 1
    assert tracker.read_calls == 0
