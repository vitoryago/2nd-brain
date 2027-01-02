"""Cancellable anticipated inference with a single in-flight prediction per key.

The caller starts speculative work keyed by a scene/plan signature, then later
takes the result if it is ready and still relevant. Only one prediction may be
in flight at a time so stale work never snowballs in the background.

Inferred functions must be free of side effects: cancellation can race with
submission, and a running call may finish after cancel().
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Optional


class Prefetch:
    """Manage one speculative future at a time, deduplicated by key."""

    def __init__(self, max_workers: int = 1, close_timeout: float = 0.5) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max(1, int(max_workers)), thread_name_prefix="bro-prefetch")
        self._lock = threading.Lock()
        self._key: Optional[str] = None
        self._future: Optional[Future] = None
        self._future_generation: int = 0
        self._result: Any = None
        self._has_result = False
        self._closed = False
        self._generation = 0
        self._close_timeout = max(0.0, float(close_timeout))

    def start(self, key: str, fn: Callable[[], object]) -> bool:
        """Start fn under key unless the same key is already running.

        Returns True when a new prediction was submitted. A different key is
        only accepted when no prediction is still executing, keeping at most
        one really running function (Future.cancel does not stop a running call).
        """
        if self._closed or not callable(fn):
            return False
        with self._lock:
            if self._key == key and (self._has_result or self._future is not None):
                return False
            old = self._future
            if old is not None and not old.done():
                old.cancel()
                return False
            self._generation += 1
            generation = self._generation
            self._key = key
            self._result = None
            self._has_result = False
            try:
                future = self._executor.submit(fn)
            except RuntimeError:
                self._future = None
                self._key = None
                return False
            self._future = future
            self._future_generation = generation
            return True

    def take(self, key: str) -> Any | None:
        """Return the result for key if ready and matching, else None (non-blocking).

        This never waits for a long-running prediction, but it yields the CPU
        while the future is transitioning to done so single-threaded test loops
        and tight callers do not starve the worker. A running prediction for a
        different/outdated key is not consumed.
        """
        while True:
            with self._lock:
                if self._closed:
                    return None
                if self._key != key:
                    return None
                if self._has_result:
                    return self._result
                future = self._future
                if future is None:
                    return None
                generation = self._generation
                future_generation = self._future_generation
            if future.cancelled() or future_generation != generation:
                return None
            if not future.done():
                from concurrent.futures import wait
                if not wait([future],timeout=0.002).done:
                    return None
            try:
                value = future.result()
            except Exception:
                with self._lock:
                    if self._future is future and self._generation == generation:
                        self._future = None
                        self._future_generation = 0
                        self._key = None
                        self._result = None
                        self._has_result = False
                return None
            with self._lock:
                if (self._future is future and self._key == key
                        and self._generation == generation):
                    self._result = value
                    self._has_result = True
                    self._future = None
                    self._future_generation = 0
                    return value
            return None

    def cancel(self) -> None:
        """Cancel any in-flight prediction and forget pending results."""
        with self._lock:
            self._generation += 1
            future = self._future
            self._future = None
            self._key = None
            self._result = None
            self._has_result = False
        if future is not None and not future.done():
            future.cancel()

    def close(self) -> None:
        """Cancel pending work and shut the executor down without hanging."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._generation += 1
            future = self._future
            self._future = None
            self._future_generation = 0
            self._key = None
            self._result = None
            self._has_result = False
        if future is not None and not future.done():
            future.cancel()
        self._executor.shutdown(wait=False, cancel_futures=True)
        deadline = time.monotonic() + self._close_timeout
        while time.monotonic() < deadline:
            if future is None or future.done():
                break
            time.sleep(0.005)
        self._executor.shutdown(wait=False)
