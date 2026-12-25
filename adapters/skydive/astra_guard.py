"""Cancellation never depends on a model response or a browser timer."""

import threading
import time


class Guard:
    def __init__(self, current=None, stopped=lambda: False):
        self.current = current
        self.stopped = stopped
        self.closed = threading.Event()
        self.last = time.monotonic()
        self.lock = threading.Lock()

    def __enter__(self):
        if self.current:
            self.confirm()
            self.thread = threading.Thread(target=self._watch, daemon=True)
            self.thread.start()
        return self

    def __exit__(self, *args):
        self.closed.set()
        if self.current:
            self.thread.join(timeout=9)

    def cancelled(self):
        if self.stopped() or (self.current and time.monotonic() - self.last > 4):
            self.closed.set()
        return self.closed.is_set()

    def confirm(self):
        with self.lock:
            if self.current and not self.cancelled():
                try:
                    valid = self.current()
                except Exception:
                    valid = False
                if not valid or self.cancelled():
                    self.closed.set()
                else:
                    self.last = time.monotonic()
            if self.cancelled():
                raise InterruptedError("Task was cancelled or confirmation expired")

    def _watch(self):
        while not self.closed.wait(1.5):
            try:
                self.confirm()
            except InterruptedError:
                return
