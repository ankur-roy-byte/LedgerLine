"""Transfers blueprint — initiate (write) and status (read).

``POST /transfers/`` only kicks off the saga: it debits the source synchronously
and returns ``202 INITIATED``. The credit happens asynchronously in the saga
worker, so clients poll ``GET /transfers/{id}`` for the final status.
"""
from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from ledgerline.application.query_handlers.get_transfer import GetTransferStatus
from ledgerline.domain.commands import InitiateTransfer
from ledgerline.errors import error_body
from ledgerline.interfaces.http.decorators import container, idempotent
from ledgerline.interfaces.http.schemas.transfers import (
    InitiateTransferSchema,
    TransferStatusSchema,
)

transfers_bp = Blueprint("transfers", __name__, url_prefix="/transfers")


@transfers_bp.post("/")
@jwt_required()
@idempotent(scope="transfer")
def initiate_transfer():
    data = InitiateTransferSchema().load(request.get_json(force=True))
    transfer_id = container().command_bus().dispatch(
        InitiateTransfer(
            from_account_id=data["from_account_id"],
            to_account_id=data["to_account_id"],
            amount=data["amount"],
            idempotency_key=request.headers.get("Idempotency-Key"),
        )
    )
    return {"transfer_id": str(transfer_id), "status": "INITIATED"}, 202


@transfers_bp.get("/<uuid:transfer_id>")
@jwt_required()
def get_transfer(transfer_id: uuid.UUID):
    dto = container().query_bus().dispatch(GetTransferStatus(transfer_id=transfer_id))
    if dto is None:
        return jsonify(error_body("not_found", "Unknown transfer")), 404
    return TransferStatusSchema().dump(dto), 200
