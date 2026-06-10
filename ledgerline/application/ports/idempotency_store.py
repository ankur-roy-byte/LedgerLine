"""``IIdempotencyStore`` port — dedup keys for at-most-once command effects."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class StoredResponse:
    status_code: int
    body: Any


class IIdempotencyStore(Protocol):
    def get(self, key: str) -> StoredResponse | None:
        ...

    def begin(self, key: str) -> bool:
        """Atomically claim ``key``. Returns True if we won the race and should
        execute; False if another request already holds it (in flight or done)."""
        ...

    def store(self, key: str, response: StoredResponse) -> None:
        ...

    def release(self, key: str) -> None:
        """Release a claim that ended in failure, so the client may retry."""
        ...
