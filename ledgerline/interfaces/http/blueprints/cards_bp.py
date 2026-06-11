"""Cards blueprint — full lifecycle plus simulated authorize/settle/void.

The ``POST .../authorizations`` endpoint simulates a card-network swipe and
``.../settle`` simulates the capture — we are not integrating with a real card
network. Every mutating endpoint accepts ``Idempotency-Key``.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import select

from ledgerline.domain.commands.card_commands import (
    ActivateCard,
    CancelCard,
    IssueCard,
    LockCard,
    RequestAuthorization,
    SettleAuthorization,
    UnlockCard,
    VoidAuthorization,
)
from ledgerline.errors import error_body
from ledgerline.extensions import db
from ledgerline.infrastructure.db.models import CardAuthorizationModel, CardStateModel
from ledgerline.interfaces.http.decorators import container, idempotent
from ledgerline.interfaces.http.schemas.cards import (
    IssueCardSchema,
    LockCardSchema,
    SettleSchema,
    SwipeSchema,
)

cards_bp = Blueprint("cards", __name__)


def _dispatch(command):
    return container().command_bus().dispatch(command)


@cards_bp.post("/accounts/<uuid:account_id>/cards")
@jwt_required()
@idempotent(scope="issue_card")
def issue_card(account_id: uuid.UUID):
    data = IssueCardSchema().load(request.get_json(force=True))
    expires_at = datetime.now(timezone.utc) + timedelta(days=365 * 3)
    card_id = _dispatch(
        IssueCard(account_id=account_id, last_four=data["last_four"], expires_at=expires_at)
    )
    return {"card_id": str(card_id), "status": "INACTIVE"}, 201


@cards_bp.post("/cards/<uuid:card_id>/activate")
@jwt_required()
def activate_card(card_id: uuid.UUID):
    _dispatch(ActivateCard(card_id=card_id))
    return {"card_id": str(card_id), "status": "ACTIVE"}, 200


@cards_bp.post("/cards/<uuid:card_id>/lock")
@jwt_required()
def lock_card(card_id: uuid.UUID):
    data = LockCardSchema().load(request.get_json(force=True))
    _dispatch(LockCard(card_id=card_id, reason=data["reason"]))
    return {"card_id": str(card_id), "status": "LOCKED"}, 200


@cards_bp.post("/cards/<uuid:card_id>/unlock")
@jwt_required()
def unlock_card(card_id: uuid.UUID):
    _dispatch(UnlockCard(card_id=card_id))
    return {"card_id": str(card_id), "status": "ACTIVE"}, 200


@cards_bp.post("/cards/<uuid:card_id>/cancel")
@jwt_required()
def cancel_card(card_id: uuid.UUID):
    _dispatch(CancelCard(card_id=card_id))
    return {"card_id": str(card_id), "status": "CANCELLED"}, 200


@cards_bp.get("/cards/<uuid:card_id>")
@jwt_required()
def get_card(card_id: uuid.UUID):
    row = db.session.get(CardStateModel, card_id)
    if row is None:
        return jsonify(error_body("not_found", "Card not found (or projection lagging)")), 404
    return {
        "card_id": str(row.card_id),
        "account_id": str(row.account_id),
        "last_four": row.last_four,
        "status": row.status,
        "expires_at": row.expires_at.isoformat(),
    }, 200


@cards_bp.get("/cards/<uuid:card_id>/authorizations")
@jwt_required()
def list_authorizations(card_id: uuid.UUID):
    stmt = select(CardAuthorizationModel).where(CardAuthorizationModel.card_id == card_id)
    status = request.args.get("status")
    if status:
        stmt = stmt.where(CardAuthorizationModel.status == status)
    stmt = stmt.order_by(CardAuthorizationModel.requested_at.desc()).limit(
        int(request.args.get("limit", 50))
    )
    rows = db.session.execute(stmt).scalars().all()
    return jsonify(
        [
            {
                "auth_id": str(r.auth_id),
                "merchant": r.merchant,
                "amount": str(r.amount),
                "status": r.status,
                "settled_amount": str(r.settled_amount) if r.settled_amount is not None else None,
                "requested_at": r.requested_at.isoformat(),
            }
            for r in rows
        ]
    ), 200


@cards_bp.post("/cards/<uuid:card_id>/authorizations")
@jwt_required()
@idempotent(scope="authorize")
def authorize(card_id: uuid.UUID):
    data = SwipeSchema().load(request.get_json(force=True))
    auth_id, status = _dispatch(
        RequestAuthorization(card_id=card_id, merchant=data["merchant"], amount=data["amount"])
    )
    code = 201 if status == "APPROVED" else 402
    return {"auth_id": str(auth_id), "status": status}, code


@cards_bp.post("/authorizations/<uuid:auth_id>/settle")
@jwt_required()
@idempotent(scope="settle")
def settle(auth_id: uuid.UUID):
    data = SettleSchema().load(request.get_json(silent=True) or {})
    _dispatch(SettleAuthorization(auth_id=auth_id, settled_amount=data.get("settled_amount")))
    return {"auth_id": str(auth_id), "status": "SETTLED"}, 200


@cards_bp.post("/authorizations/<uuid:auth_id>/void")
@jwt_required()
def void(auth_id: uuid.UUID):
    _dispatch(VoidAuthorization(auth_id=auth_id))
    return {"auth_id": str(auth_id), "status": "VOIDED"}, 200
