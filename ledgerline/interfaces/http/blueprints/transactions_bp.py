"""Transactions blueprint — deposits, withdrawals (write) and history (read).

Mounted under ``/accounts`` so the URLs read naturally
(``/accounts/<id>/deposits/``). The mutating routes are ``@idempotent``: a retry
with the same ``Idempotency-Key`` will not double-deposit.
"""
from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from ledgerline.application.query_handlers.list_transactions import ListTransactions
from ledgerline.domain.commands import DepositMoney, WithdrawMoney
from ledgerline.interfaces.http.decorators import container, idempotent
from ledgerline.interfaces.http.schemas.accounts import (
    DepositSchema,
    TransactionSchema,
    WithdrawSchema,
)

transactions_bp = Blueprint("transactions", __name__, url_prefix="/accounts")


@transactions_bp.post("/<uuid:account_id>/deposits/")
@jwt_required()
@idempotent(scope="deposit")
def deposit(account_id: uuid.UUID):
    data = DepositSchema().load(request.get_json(force=True))
    container().command_bus().dispatch(
        DepositMoney(
            account_id=account_id,
            amount=data["amount"],
            source=data["source"],
            idempotency_key=request.headers.get("Idempotency-Key"),
        )
    )
    return {"account_id": str(account_id), "status": "ACCEPTED"}, 202


@transactions_bp.post("/<uuid:account_id>/withdrawals/")
@jwt_required()
@idempotent(scope="withdraw")
def withdraw(account_id: uuid.UUID):
    data = WithdrawSchema().load(request.get_json(force=True))
    container().command_bus().dispatch(
        WithdrawMoney(
            account_id=account_id,
            amount=data["amount"],
            destination=data["destination"],
            idempotency_key=request.headers.get("Idempotency-Key"),
        )
    )
    return {"account_id": str(account_id), "status": "ACCEPTED"}, 202


@transactions_bp.get("/<uuid:account_id>/transactions")
@jwt_required()
def list_transactions(account_id: uuid.UUID):
    from datetime import datetime

    def _ts(name: str):
        raw = request.args.get(name)
        return datetime.fromisoformat(raw) if raw else None

    query = ListTransactions(
        account_id=account_id,
        from_ts=_ts("from"),
        to_ts=_ts("to"),
        kind=request.args.get("kind"),
        limit=int(request.args.get("limit", 50)),
    )
    rows = container().query_bus().dispatch(query)
    return jsonify(TransactionSchema(many=True).dump(rows)), 200
