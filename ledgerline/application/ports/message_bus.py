"""``IMessageBus`` port — publish/consume over a stream (Redis Streams adapter)."""
from __future__ import annotations

from typing import Callable, Protocol

from ledgerline.application.ports.event_store import StoredEvent


class IMessageBus(Protocol):
    def publish(self, event: StoredEvent) -> str:
        """Publish one stored event; returns the stream message id."""
        ...

    def publish_many(self, events: list[StoredEvent]) -> None:
        ...


# A consumed message carries the stream id (for XACK) and the decoded fields.
ConsumeHandler = Callable[[str, dict[str, str]], None]


class IStreamConsumer(Protocol):
    def ensure_group(self) -> None:
        ...

    def consume(self, handler: ConsumeHandler, *, block_ms: int = 5000, count: int = 10) -> int:
        """Read a batch via the consumer group, dispatch to ``handler``, XACK on
        success. Returns the number of messages processed."""
        ...

    def claim_stale(self, handler: ConsumeHandler, *, min_idle_ms: int = 60000) -> int:
        """Reclaim and reprocess messages pending on dead consumers."""
        ...
