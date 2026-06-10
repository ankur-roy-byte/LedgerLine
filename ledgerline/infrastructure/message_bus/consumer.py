"""Redis Streams consumer group — implements ``IStreamConsumer``.

Consumer groups give us competing consumers with per-message acknowledgement:
``XREADGROUP`` hands a message to exactly one consumer and tracks it as
*pending* until ``XACK``. If a worker crashes mid-handle, the message stays in
the pending entries list (PEL) and ``claim_stale`` (``XAUTOCLAIM``) lets another
worker pick it up — that is how we get at-least-once delivery and crash
recovery.
"""
from __future__ import annotations

from redis import Redis
from redis.exceptions import ResponseError

from ledgerline.application.ports.message_bus import ConsumeHandler
from ledgerline.logging import get_logger

log = get_logger("consumer")


class RedisStreamConsumer:
    def __init__(self, redis: Redis, *, stream: str, group: str, consumer_name: str) -> None:
        self._redis = redis
        self._stream = stream
        self._group = group
        self._consumer = consumer_name

    def ensure_group(self) -> None:
        try:
            # MKSTREAM creates the stream if it does not exist yet.
            self._redis.xgroup_create(self._stream, self._group, id="0", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise  # group already exists is fine; anything else is not

    def consume(self, handler: ConsumeHandler, *, block_ms: int = 5000, count: int = 10) -> int:
        resp = self._redis.xreadgroup(
            self._group,
            self._consumer,
            {self._stream: ">"},
            count=count,
            block=block_ms,
        )
        if not resp:
            return 0
        processed = 0
        for _stream, messages in resp:
            for msg_id, fields in messages:
                try:
                    handler(msg_id, fields)
                    self._redis.xack(self._stream, self._group, msg_id)
                    processed += 1
                except Exception:
                    # Leave unacked → stays pending → retried/claimed later.
                    log.error("consume_failed", msg_id=msg_id, exc_info=True)
        return processed

    def claim_stale(self, handler: ConsumeHandler, *, min_idle_ms: int = 60000) -> int:
        cursor = "0-0"
        processed = 0
        while True:
            cursor, messages, _deleted = self._redis.xautoclaim(
                self._stream, self._group, self._consumer, min_idle_time=min_idle_ms, start_id=cursor
            )
            for msg_id, fields in messages:
                try:
                    handler(msg_id, fields)
                    self._redis.xack(self._stream, self._group, msg_id)
                    processed += 1
                except Exception:
                    log.error("claim_failed", msg_id=msg_id, exc_info=True)
            if cursor == "0-0":
                return processed
