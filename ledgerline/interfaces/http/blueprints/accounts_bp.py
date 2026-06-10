"""Accounts blueprint — write side (open/freeze) + a couple of read/audit routes.

Writes go through the command bus; reads go through the query bus (projection) or,
for audit/time-travel, straight to the event store. The blueprint never imports a
domain aggregate to mutate it — it builds a command and dispatches.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from ledgerline.domain.aggregates import Account
from ledgerline.domain.commands import FreezeAccount, OpenAccount, UnfreezeAccount
from ledgerline.domain.value_objects import Currency
from ledgerline.errors import error_body
from ledgerline.infrastructure.event_store.serializer import serialize_payload
from ledgerline.interfaces.http.decorators import container, current_user_id, require_role
from ledgerline.interfaces.http.schemas.accounts import (
    AccountBalanceSchema,
    FreezeSchema,
    OpenAccountSchema,
)
from ledgerline.application.query_handlers.get_balance import GetBalance

accounts_bp = Blueprint("accounts", __name__, url_prefix="/accounts")


@accounts_bp.post("/")
@jwt_required()
def open_account():
    data = OpenAccountSchema().load(request.get_json(force=True))
    command = OpenAccount(owner_id=current_user_id(), currency=Currency.parse(data["currency"]))
    account_id = container().command_bus().dispatch(command)
    return {"account_id": str(account_id)}, 201


@accounts_bp.post("/<uuid:account_id>/freeze")
@require_role("admin", "compliance")
def freeze_account(account_id: uuid.UUID):
    data = FreezeSchema().load(request.get_json(force=True))
    container().command_bus().dispatch(FreezeAccount(account_id=account_id, reason=data["reason"]))
    return {"account_id": str(account_id), "status": "FROZEN"}, 200


@accounts_bp.post("/<uuid:account_id>/unfreeze")
@require_role("admin", "compliance")
def unfreeze_account(account_id: uuid.UUID):
    container().command_bus().dispatch(UnfreezeAccount(account_id=account_id))
    return {"account_id": str(account_id), "status": "ACTIVE"}, 200


@accounts_bp.get("/<uuid:account_id>")
@jwt_required()
def get_account(account_id: uuid.UUID):
    """Read from the projection — never replays the event store."""
    dto = container().query_bus().dispatch(GetBalance(account_id=account_id))
    if dto is None:
        return jsonify(error_body("not_found", "Account not found (or projection lagging)")), 404
    return AccountBalanceSchema().dump(dto), 200


# --------------------------------------------------------------------- #
# Audit / time travel (Phase 6) — these intentionally hit the event store.
# --------------------------------------------------------------------- #
@accounts_bp.get("/<uuid:account_id>/events")
@jwt_required()
def get_events(account_id: uuid.UUID):
    store = container().event_store()
    stream = store.load_stream(account_id)
    if not stream:
        return jsonify(error_body("not_found", "No event stream for this account")), 404
    return {
        "account_id": str(account_id),
        "events": [
            {
                "global_seq": se.global_seq,
                "version": se.aggregate_version,
                "type": se.event_type,
                "occurred_at": se.event.occurred_at.isoformat(),
                "correlation_id": se.metadata.correlation_id,
                "payload": serialize_payload(se.event),
            }
            for se in stream
        ],
    }, 200


@accounts_bp.get("/<uuid:account_id>/state-at")
@jwt_required()
def state_at(account_id: uuid.UUID):
    raw = request.args.get("at")
    if not raw:
        return jsonify(error_body("bad_request", "Query param 'at' (ISO timestamp) is required")), 400
    try:
        at = datetime.fromisoformat(raw)
    except ValueError:
        return jsonify(error_body("bad_request", f"Invalid timestamp: {raw}")), 400

    store = container().event_store()
    stream = store.load_stream_until(account_id, until=at)
    if not stream:
        return jsonify(error_body("not_found", "No events at or before that time")), 404

    account = Account.load(account_id, [se.event for se in stream])
    return {
        "account_id": str(account_id),
        "as_of": at.isoformat(),
        "version": account.version,
        "state": account.to_snapshot(),
    }, 200
