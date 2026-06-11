from __future__ import annotations

from marshmallow import Schema, fields, validate

_POSITIVE = validate.Range(min=0, min_inclusive=False)


class IssueCardSchema(Schema):
    last_four = fields.String(required=True, validate=validate.Length(equal=4))


class LockCardSchema(Schema):
    reason = fields.String(required=True, validate=validate.Length(min=1, max=500))


class SwipeSchema(Schema):
    merchant = fields.String(required=True, validate=validate.Length(min=1, max=200))
    amount = fields.Decimal(required=True, as_string=True, validate=_POSITIVE)


class SettleSchema(Schema):
    settled_amount = fields.Decimal(
        load_default=None, allow_none=True, as_string=True, validate=_POSITIVE
    )
