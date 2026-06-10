"""Redis-backed idempotency store — implements ``IIdempotencyStore``.

``begin`` uses ``SET key … NX`` so claiming a key is atomic: exactly one
concurrent request wins and executes; the rest see the in-flight marker. Once the
handler finishes, the stored response is cached so a retry with the same
``Idempotency-Key`` replays the original result instead of double-charging.
"""
from __future__ import annotations

import json

from redis import Redis

from ledgerline.application.ports.idempotency_store import StoredResponse

_INFLIGHT = "__inflight__"


class RedisIdempotencyStore:
    def __init__(self, redis: Redis, *, ttl_hours: int = 24) -> None:
        self._redis = redis
        self._ttl_seconds = ttl_hours * 3600

    @staticmethod
    def _key(key: str) -> str:
        return f"idem:{key}"

    def get(self, key: str) -> StoredResponse | None:
        raw = self._redis.get(self._key(key))
        if not raw or raw == _INFLIGHT:
            return None
        data = json.loads(raw)
        return StoredResponse(status_code=data["status_code"], body=data["body"])

    def begin(self, key: str) -> bool:
        # Atomically claim the key for this request only if absent.
        return bool(
            self._redis.set(self._key(key), _INFLIGHT, nx=True, ex=self._ttl_seconds)
        )

    def store(self, key: str, response: StoredResponse) -> None:
        self._redis.set(
            self._key(key),
            json.dumps({"status_code": response.status_code, "body": response.body}),
            ex=self._ttl_seconds,
        )

    def release(self, key: str) -> None:
        self._redis.delete(self._key(key))
