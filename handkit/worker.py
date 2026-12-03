"""Run camera reads on a background thread so the game loop stays responsive."""

import threading
import time

from handkit.tracker import HandFrame


class TrackerThread:
    """Wrap a tracker with open/read/close on a daemon thread."""

    def __init__(self, tracker) -> None:
        self.tracker = tracker
        self._lock = threading.Lock()
        self._frame = HandFrame(None, None)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._closed = False

    def start(self) -> bool:
        """Open the tracker and start reading frames. Returns the open result."""
        if not self.tracker.open():
            return False

        self._closed = False
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="handkit-tracker",
            daemon=True,
        )
        self._thread.start()
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            frame = self.tracker.read()
            with self._lock:
                self._frame = frame
            time.sleep(0.001)

    def latest(self) -> HandFrame:
        with self._lock:
            return self._frame

    def stop(self) -> None:
        """Stop the loop, join the thread and close the tracker once."""
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._thread = None

        if not self._closed:
            self._closed = True
            self.tracker.close()
