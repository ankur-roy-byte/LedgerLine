"""Global error handlers — registered once in the application factory.

Domain exceptions are pure Python and know nothing about HTTP. This is the
*only* place that knows the mapping from a business failure (``InsufficientFunds``)
to a transport status code (422). That keeps the domain framework-free while
still giving callers meaningful HTTP semantics.
"""
from __future__ import annotations

from typing import Any

from marshmallow import ValidationError
from werkzeug.exceptions import HTTPException

from ledgerline.domain.exceptions import (
    AccountFrozenError,
    AccountNotFrozenError,
    AggregateNotFoundError,
    AlreadyOpenedError,
    AlreadyRegisteredError,
    ConcurrencyError,
    CurrencyMismatchError,
    CustomerNotVerifiedError,
    DomainError,
    EmailAlreadyRegisteredError,
    InsufficientFundsError,
    InvalidAmountError,
    InvalidKycTransitionError,
    NotOpenedError,
    NotRegisteredError,
)
from ledgerline.logging import get_logger

log = get_logger("errors")

# Domain failure → HTTP status. Anything not listed falls back to 422
# (the request was well-formed but violated a business rule).
DOMAIN_STATUS: dict[type[DomainError], int] = {
    AlreadyOpenedError: 409,
    NotOpenedError: 404,
    AggregateNotFoundError: 404,
    InsufficientFundsError: 422,
    AccountFrozenError: 409,
    AccountNotFrozenError: 409,
    CurrencyMismatchError: 422,
    InvalidAmountError: 400,
    ConcurrencyError: 409,
    AlreadyRegisteredError: 409,
    NotRegisteredError: 404,
    InvalidKycTransitionError: 409,
    CustomerNotVerifiedError: 403,
    EmailAlreadyRegisteredError: 409,
}


def error_body(code: str, message: str, **extra: Any) -> dict[str, Any]:
    body = {"error": {"code": code, "message": message}}
    if extra:
        body["error"].update(extra)
    return body


def register_error_handlers(app) -> None:
    from flask import jsonify

    @app.errorhandler(ValidationError)
    def _handle_marshmallow(err: ValidationError):
        return jsonify(error_body("validation_error", "Invalid request", fields=err.messages)), 400

    @app.errorhandler(DomainError)
    def _handle_domain(err: DomainError):
        status = next(
            (s for t, s in DOMAIN_STATUS.items() if isinstance(err, t)), 422
        )
        code = type(err).__name__
        if status >= 500:
            log.error("domain_error", code=code, message=str(err))
        return jsonify(error_body(code, str(err))), status

    @app.errorhandler(HTTPException)
    def _handle_http(err: HTTPException):
        return jsonify(error_body(err.name.replace(" ", "_").lower(), err.description or err.name)), err.code

    @app.errorhandler(Exception)
    def _handle_unexpected(err: Exception):
        log.error("unhandled_exception", error=str(err), error_type=type(err).__name__, exc_info=True)
        return jsonify(error_body("internal_error", "An unexpected error occurred")), 500
