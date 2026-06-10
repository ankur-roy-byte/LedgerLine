from __future__ import annotations

from marshmallow import Schema, fields, validate


class InitiateTransferSchema(Schema):
    from_account_id = fields.UUID(required=True)
    to_account_id = fields.UUID(required=True)
    amount = fields.Decimal(
        required=True, as_string=True, validate=validate.Range(min=0, min_inclusive=False)
    )


class TransferStatusSchema(Schema):
    transfer_id = fields.UUID()
    from_account_id = fields.UUID()
    to_account_id = fields.UUID()
    amount = fields.Decimal(as_string=True)
    currency = fields.String()
    status = fields.String()
    reason = fields.String(allow_none=True)
