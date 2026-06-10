from __future__ import annotations

from marshmallow import Schema, fields, validate

from ledgerline.domain.value_objects import Currency

_CURRENCIES = [c.value for c in Currency]
_ACCOUNT_TYPES = ["SAVINGS", "CURRENT", "FIXED_DEPOSIT"]


class RegisterCustomerSchema(Schema):
    email = fields.Email(required=True)
    full_name = fields.String(required=True, validate=validate.Length(min=1, max=200))


class OpenCustomerAccountSchema(Schema):
    currency = fields.String(required=True, validate=validate.OneOf(_CURRENCIES))
    account_type = fields.String(load_default="SAVINGS", validate=validate.OneOf(_ACCOUNT_TYPES))
    nickname = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=100))


class SubmitKycSchema(Schema):
    document_refs = fields.List(fields.String(), required=True, validate=validate.Length(min=1))


class KycDecisionSchema(Schema):
    # used for reject/resubmission (reason); verify needs no body
    reason = fields.String(required=True, validate=validate.Length(min=1, max=500))
