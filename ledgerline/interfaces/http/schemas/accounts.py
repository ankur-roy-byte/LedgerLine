from __future__ import annotations

from marshmallow import Schema, fields, validate

from ledgerline.domain.value_objects import Currency

_CURRENCIES = [c.value for c in Currency]
_POSITIVE = validate.Range(min=0, min_inclusive=False)


class OpenAccountSchema(Schema):
    currency = fields.String(required=True, validate=validate.OneOf(_CURRENCIES))


class DepositSchema(Schema):
    amount = fields.Decimal(required=True, as_string=True, validate=_POSITIVE)
    source = fields.String(required=True, validate=validate.Length(min=1, max=200))


class WithdrawSchema(Schema):
    amount = fields.Decimal(required=True, as_string=True, validate=_POSITIVE)
    destination = fields.String(required=True, validate=validate.Length(min=1, max=200))


class FreezeSchema(Schema):
    reason = fields.String(required=True, validate=validate.Length(min=1, max=500))


# --- responses ---
class AccountBalanceSchema(Schema):
    account_id = fields.UUID()
    owner_id = fields.UUID()
    currency = fields.String()
    balance = fields.Decimal(as_string=True)
    is_frozen = fields.Boolean()
    updated_at = fields.DateTime()


class TransactionSchema(Schema):
    id = fields.Integer()
    account_id = fields.UUID()
    kind = fields.String()
    amount = fields.Decimal(as_string=True)
    counterparty = fields.UUID(allow_none=True)
    transfer_id = fields.UUID(allow_none=True)
    occurred_at = fields.DateTime()


class RegisterSchema(Schema):
    email = fields.Email(required=True)
    password = fields.String(required=True, validate=validate.Length(min=8, max=128))


class LoginSchema(Schema):
    email = fields.Email(required=True)
    password = fields.String(required=True)
