"""Customers blueprint — registration, profile, KYC, and account listing.

Accounts are listed from the ``customer_accounts`` projection, never from the
Customer aggregate (which deliberately does not know its accounts).
"""
from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import select

from ledgerline.domain.commands import OpenAccount
from ledgerline.domain.value_objects import Currency
from ledgerline.extensions import db
from ledgerline.infrastructure.db.models import CustomerAccountModel
from ledgerline.interfaces.http.decorators import container, current_user_id, idempotent
from ledgerline.interfaces.http.schemas.customers import OpenCustomerAccountSchema

customers_bp = Blueprint("customers", __name__, url_prefix="/customers")


@customers_bp.post("/<uuid:customer_id>/accounts/")
@jwt_required()
@idempotent(scope="open_account")
def open_account_for_customer(customer_id: uuid.UUID):
    data = OpenCustomerAccountSchema().load(request.get_json(force=True))
    account_id = container().command_bus().dispatch(
        OpenAccount(
            owner_id=current_user_id(),
            currency=Currency.parse(data["currency"]),
            customer_id=customer_id,
            account_type=data["account_type"],
            nickname=data.get("nickname"),
        )
    )
    return {"account_id": str(account_id), "customer_id": str(customer_id)}, 201


@customers_bp.get("/<uuid:customer_id>/accounts/")
@jwt_required()
def list_customer_accounts(customer_id: uuid.UUID):
    rows = (
        db.session.execute(
            select(CustomerAccountModel).where(CustomerAccountModel.customer_id == customer_id)
        )
        .scalars()
        .all()
    )
    return jsonify(
        [
            {
                "account_id": str(r.account_id),
                "currency": r.currency,
                "account_type": r.account_type,
                "nickname": r.nickname,
                "opened_at": r.opened_at.isoformat(),
            }
            for r in rows
        ]
    ), 200
