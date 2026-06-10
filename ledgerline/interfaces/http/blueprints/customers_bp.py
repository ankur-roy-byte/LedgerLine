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
from ledgerline.domain.commands.customer_commands import (
    RegisterCustomer,
    RejectKyc,
    RequestKycResubmission,
    SubmitKycDocuments,
    VerifyKyc,
)
from ledgerline.domain.exceptions import EmailAlreadyRegisteredError
from ledgerline.domain.value_objects import Currency
from ledgerline.errors import error_body
from ledgerline.extensions import db
from ledgerline.infrastructure.db.models import CustomerAccountModel, CustomerProfileModel
from ledgerline.interfaces.http.decorators import (
    container,
    current_user_id,
    idempotent,
    require_role,
)
from ledgerline.interfaces.http.schemas.customers import (
    KycDecisionSchema,
    OpenCustomerAccountSchema,
    RegisterCustomerSchema,
    SubmitKycSchema,
)

customers_bp = Blueprint("customers", __name__, url_prefix="/customers")


@customers_bp.post("/")
@jwt_required()
@idempotent(scope="register_customer")
def register_customer():
    data = RegisterCustomerSchema().load(request.get_json(force=True))
    # Eventually-consistent uniqueness check against the projection; the DB
    # unique constraint is the race backstop (a concurrent winner gets 409).
    existing = db.session.execute(
        select(CustomerProfileModel.customer_id).where(CustomerProfileModel.email == data["email"])
    ).first()
    if existing is not None:
        raise EmailAlreadyRegisteredError(f"Email {data['email']} is already registered")
    customer_id = container().command_bus().dispatch(
        RegisterCustomer(email=data["email"], full_name=data["full_name"])
    )
    return {"customer_id": str(customer_id)}, 201


@customers_bp.get("/<uuid:customer_id>")
@jwt_required()
def get_customer(customer_id: uuid.UUID):
    row = db.session.get(CustomerProfileModel, customer_id)
    if row is None:
        return jsonify(error_body("not_found", "Customer not found (or projection lagging)")), 404
    return {
        "customer_id": str(row.customer_id),
        "email": row.email,
        "full_name": row.full_name,
        "kyc_status": row.kyc_status,
        "phones": row.phones,
        "addresses": row.addresses,
        "registered_at": row.registered_at.isoformat(),
    }, 200


@customers_bp.post("/<uuid:customer_id>/kyc/documents")
@jwt_required()
def submit_kyc(customer_id: uuid.UUID):
    data = SubmitKycSchema().load(request.get_json(force=True))
    container().command_bus().dispatch(
        SubmitKycDocuments(customer_id=customer_id, document_refs=data["document_refs"])
    )
    return {"customer_id": str(customer_id), "kyc_status": "DOCUMENTS_SUBMITTED"}, 200


@customers_bp.post("/<uuid:customer_id>/kyc/verify")
@require_role("admin", "compliance")
def verify_kyc(customer_id: uuid.UUID):
    container().command_bus().dispatch(
        VerifyKyc(customer_id=customer_id, verified_by=str(current_user_id()))
    )
    return {"customer_id": str(customer_id), "kyc_status": "VERIFIED"}, 200


@customers_bp.post("/<uuid:customer_id>/kyc/reject")
@require_role("admin", "compliance")
def reject_kyc(customer_id: uuid.UUID):
    data = KycDecisionSchema().load(request.get_json(force=True))
    container().command_bus().dispatch(RejectKyc(customer_id=customer_id, reason=data["reason"]))
    return {"customer_id": str(customer_id), "kyc_status": "REJECTED"}, 200


@customers_bp.post("/<uuid:customer_id>/kyc/resubmit")
@require_role("admin", "compliance")
def request_resubmission(customer_id: uuid.UUID):
    data = KycDecisionSchema().load(request.get_json(force=True))
    container().command_bus().dispatch(
        RequestKycResubmission(customer_id=customer_id, reason=data["reason"])
    )
    return {"customer_id": str(customer_id), "kyc_status": "UNVERIFIED"}, 200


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
