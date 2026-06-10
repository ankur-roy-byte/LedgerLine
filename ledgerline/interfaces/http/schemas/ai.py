from __future__ import annotations

from marshmallow import Schema, fields, validate


class AskSchema(Schema):
    question = fields.String(required=True, validate=validate.Length(min=3, max=1000))


class AskResponseSchema(Schema):
    answer = fields.String()
    queries_used = fields.List(fields.String())
    rows_sampled = fields.List(fields.Dict())
