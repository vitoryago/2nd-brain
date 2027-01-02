"""Scene evidence signatures used to validate and cancel anticipated inference."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable, Optional


def signature(jpeg: bytes, window: str) -> str:
    """Return a stable hash binding the captured pixels to the source window.

    The window identifier is hashed first so callers can cheaply compare focus
    changes before considering the (potentially larger) JPEG payload.
    """
    h = hashlib.sha256()
    h.update((window or "").encode("utf-8", "replace"))
    h.update(b"\x00")
    h.update(jpeg or b"")
    return h.hexdigest()


def window_signature(window: str) -> str:
    """Return a cheap focus fingerprint independent of the pixel payload."""
    h = hashlib.sha256()
    h.update((window or "").encode("utf-8", "replace"))
    return h.hexdigest()


@dataclass
class Evidence:
    """Snapshot of the scene the current plan was inferred from."""

    jpeg: bytes
    window: str
    digest: str = ""

    def __post_init__(self) -> None:
        if not self.digest:
            self.digest = signature(self.jpeg, self.window)

    def matches(self, jpeg: bytes, window: str) -> bool:
        return signature(jpeg, window) == self.digest

    def focus_matches(self, window: str) -> bool:
        return window_signature(self.window) == window_signature(window)

class EvidenceGuard:
    """Tracks and revalidates scene signatures for anticipated actions.

    The guard is intentionally dumb: callers record the signature observed when
    a plan was produced, then ask whether the scene is still the same before
    executing anything that depended on that plan.
    """

    def __init__(self, on_change: Optional[Callable[[], Any]] = None) -> None:
        self._expected: Optional[str] = None
        self._expected_window: Optional[str] = None
        self._on_change = on_change
    @property
    def expected(self) -> Optional[str]:
        return self._expected

    @property
    def expected_window(self) -> Optional[str]:
        return self._expected_window

    def record(self, jpeg: bytes, window: str) -> str:
        self._expected = signature(jpeg, window)
        self._expected_window = window_signature(window)
        return self._expected

    def observe(self, jpeg: bytes, window: str) -> Optional[str]:
        """Non-blocking observation used before consuming anticipated work.

        Returns the observed digest when it matches the recorded evidence,
        otherwise None. It never triggers the cancellation callback; use
        confirm_or_cancel when the caller is ready to cancel in-flight work.
        """
        if self._expected is None or self._expected_window is None:
            return None
        if window_signature(window) != self._expected_window:
            return None
        observed = signature(jpeg, window)
        return observed if observed == self._expected else None

    def matches(self, jpeg: bytes, window: str) -> bool:
        if self._expected is None or self._expected_window is None:
            return False
        if window_signature(window) != self._expected_window:
            return False
        return signature(jpeg, window) == self._expected

    def matches_digest(self, digest: Optional[str]) -> bool:
        """Compare a previously produced digest without recomputing pixels."""
        return self._expected is not None and bool(digest) and digest == self._expected

    def invalidate(self) -> None:
        self._expected = None
        self._expected_window = None

    def confirm_or_cancel(self, jpeg: bytes, window: str) -> bool:
        """Return True when evidence still matches; otherwise trigger on_change.

        The callback is how the Agent cancels an in-flight Prefetch; the guard
        itself never starts or stops work so it stays reusable and
        platform-agnostic. The current digest is returned via recompute-free
        comparison to keep this cheap enough for the local action path.
        """
        if self.matches(jpeg, window):
            return True
        self.invalidate()
        if self._on_change is not None:
            self._on_change()
        return False

    def revalidate(self, jpeg: bytes, window: str) -> tuple[bool, Optional[str]]:
        """Return (still_valid, observed_digest) without side effects.

        Unlike confirm_or_cancel this never invokes on_change. Callers use it
        to decide whether to consume a prefetched prediction and then call
        cancel()/invalidate() explicitly when the evidence changed.
        """
        if self._expected is None or self._expected_window is None:
            return False, None
        if window_signature(window) != self._expected_window:
            return False, None
        observed = signature(jpeg, window)
        return observed == self._expected, observed

    def reset(self) -> None:
        self._expected = None
        self._expected_window = None
        if self._on_change is not None:
            self._on_change()
