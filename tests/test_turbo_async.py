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

    def _is_closed(self) -> bool:
        with self._lock:
            return self._closed

    def start(self, key: str, fn: Callable[[], object]) -> bool:
        """Start fn under key unless the same key is already running.

        Returns True when a new prediction was submitted. A different key is
        only accepted when no prediction is still executing, keeping at most
        one really running function (Future.cancel does not stop a running call).
        """
        if self._is_closed() or not callable(fn):
            return False
        with self._lock:
            if self._closed:
                return False
            if self._key == key and self._future is not None and not self._future.done():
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
            self._future = None
            try:
                future = self._executor.submit(fn)
            except RuntimeError:
                self._key = None
                return False
            self._future = future
            self._future_generation = generation
            return True

    def take(self, key: str) -> Any | None:
        """Return the result for key if ready and matching, else None (non-blocking)."""
        future: Optional[Future] = None
        with self._lock:
            if self._closed:
                return None
            current_key = self._key
            if current_key != key:
                return None
            if self._has_result:
                return self._result
            future = self._future
            generation = self._generation
            future_generation = self._future_generation
        if future is None:
            return None
        if not future.done():
            time.sleep(0)
            with self._lock:
                if self._closed:
                    return None
                if self._key != key or self._future is not future:
                    return None
            if not future.done():
                return None
        if future.cancelled() or future_generation != generation:
            return None
        try:
            value = future.result()
        except Exception:
            with self._lock:
                if self._future is future:
                    self._future = None
            time.sleep(0)
            return None
        with self._lock:
            if self._closed:
                return None
            if (self._future is future and self._key == key
                    and self._generation == generation):
                self._result = value
                self._has_result = True
                self._future = None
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

import bro
from bro.anticipate import Prefetch
from bro.scene import EvidenceGuard, signature


def test_prefetch_nao_duplica_chamadas_em_voo():
    p = Prefetch()
    calls = []
    started = threading.Event()
    release = threading.Event()

    def work():
        calls.append(1)
        started.set()
        release.wait(2)
        return "ok"

    try:
        assert p.start("k1", work)
        assert started.wait(1)
        assert p.start("k1", work) is False
        assert p.start("k2", work) is False
        assert len(calls) == 1
        release.set()
        assert p.take("k1") == "ok"
        assert p.take("k1") == "ok"
        assert p.take("k2") is None
        assert len(calls) == 1
    finally:
        release.set()
        p.close()


def test_prefetch_take_nao_bloqueia_e_so_aceita_chave_atual():
    p = Prefetch()
    release = threading.Event()
    try:
        p.start("k1", lambda: (release.wait(2), "late")[1])
        assert p.take("k1") is None
        assert p.take("outra") is None
        release.set()
        for _ in range(200):
            value = p.take("k1")
            if value is not None:
                break
        assert value == "late"
        assert p.take("k1") == "late"
        assert p.take("outra") is None
    finally:
        release.set()
        p.close()


def test_cancel_elimina_resultado_obsoleto():
    p = Prefetch()
    started = threading.Event()
    release = threading.Event()

    def work():
        started.set()
        release.wait(2)
        return "old"

    try:
        p.start("k1", work)
        assert started.wait(1)
        p.cancel()
        release.set()
        assert p.take("k1") is None
    finally:
        release.set()
        p.close()


def test_erro_na_inferencia_nunca_vira_resultado():
    p = Prefetch()
    try:
        p.start("k1", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
        for _ in range(200):
            assert p.take("k1") is None
        assert p.take("k1") is None
        assert p.start("k1", lambda: "ok")
        for _ in range(200):
            value = p.take("k1")
            if value is not None:
                break
        assert value == "ok"
    finally:
        p.close()


def test_signature_muda_com_pixels_e_janela():
    assert signature(b"one", "A") != signature(b"one", "B")
    assert signature(b"one", "A") != signature(b"two", "A")
    assert signature(b"one", "A") == signature(b"one", "A")


def test_guard_invalida_evidencia_e_cancela():
    cancelled = []
    guard = EvidenceGuard(on_change=lambda: cancelled.append(1))
    guard.record(b"um", "A")
    assert guard.matches(b"um", "A")
    assert guard.confirm_or_cancel(b"outro", "A") is False
    assert cancelled == [1]
    assert guard.matches(b"um", "A") is False
    assert guard.observe(b"um", "A") is None
    guard.record(b"um", "A")
    guard.reset()
    assert guard.matches(b"um", "A") is False
    assert guard.observe(b"um", "A") is None
    guard.record(b"um", "A")
    assert guard.confirm_or_cancel(b"um", "A") is True
    assert cancelled == [1, 1]
