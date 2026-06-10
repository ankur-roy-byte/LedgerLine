"""HTTP decorators: ``@idempotent`` and ``@require_role`` + small helpers.

``@idempotent`` implements the at-most-once effect contract for mutating
endpoints: the first request with a given ``Idempotency-Key`` executes and caches
its response; retries replay that response instead of re-running the command.
``begin`` is an atomic claim, so two concurrent retries cannot both execute.
"""
from __future__ import annotations

import time
import uuid
from functools import wraps
from typing import Any, Callable

from flask import current_app, jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required

from ledgerline.application.ports.idempotency_store import StoredResponse
from ledgerline.errors import error_body


def container():
    return current_app.extensions["container"]


def current_user_id() -> uuid.UUID:
    return uuid.UUID(get_jwt_identity())


def _normalize(result: Any) -> tuple[Any, int]:
    if isinstance(result, tuple):
        return result[0], result[1]
    return result, 200


def idempotent(scope: str) -> Callable:
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            key = request.headers.get("Idempotency-Key")
            if not key:
                return fn(*args, **kwargs)

            store = container().idempotency_store()
            scoped = f"{scope}:{key}"

            cached = store.get(scoped)
            if cached is not None:
                return jsonify(cached.body), cached.status_code

            if not store.begin(scoped):
                cached = store.get(scoped)
                if cached is not None:
                    return jsonify(cached.body), cached.status_code
                return (
                    jsonify(
                        error_body(
                            "idempotency_in_progress",
                            "A request with this Idempotency-Key is already in progress",
                        )
                    ),
                    409,
                )

            try:
                body, status = _normalize(fn(*args, **kwargs))
                store.store(scoped, StoredResponse(status_code=status, body=body))
                return jsonify(body), status
            except Exception:
                # Failed → release the claim so the client may legitimately retry.
                store.release(scoped)
                raise

        return wrapper

    return decorator


def rate_limit(*, limit: int, window: int, scope: str) -> Callable:
    """Fixed-window per-client rate limit, backed by Redis.

    Keyed by client IP + scope + time bucket. ``INCR`` + ``EXPIRE`` makes the
    counter atomic and self-cleaning. Disabled when ``RATELIMIT_ENABLED`` is
    False (tests) so suites don't have to reason about throttling.
    """

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            if current_app.config.get("RATELIMIT_ENABLED", True) is False:
                return fn(*args, **kwargs)
            redis = container().redis
            client = request.remote_addr or "anonymous"
            key = f"rl:{scope}:{client}:{int(time.time() // window)}"
            count = redis.incr(key)
            if count == 1:
                redis.expire(key, window)
            if count > limit:
                return jsonify(error_body("rate_limited", "Too many requests, slow down")), 429
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_role(*roles: str) -> Callable:
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        @jwt_required()
        def wrapper(*args: Any, **kwargs: Any):
            if get_jwt().get("role") not in roles:
                return jsonify(error_body("forbidden", "Insufficient role")), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator
