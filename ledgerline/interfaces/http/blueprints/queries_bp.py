"""Queries/reports blueprint — pure read side (projections only)."""
from __future__ import annotations

import uuid
from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from ledgerline.application.query_handlers.suspicious_activity import GetSuspiciousActivity
from ledgerline.interfaces.http.decorators import container

queries_bp = Blueprint("queries", __name__)


def _ts(name: str) -> datetime | None:
    raw = request.args.get(name)
    return datetime.fromisoformat(raw) if raw else None


@queries_bp.get("/reports/suspicious")
@jwt_required()
def suspicious():
    account = request.args.get("account_id")
    query = GetSuspiciousActivity(
        from_ts=_ts("from"),
        to_ts=_ts("to"),
        rule=request.args.get("rule"),
        account_id=uuid.UUID(account) if account else None,
        limit=int(request.args.get("limit", 100)),
    )
    rows = container().query_bus().dispatch(query)
    return jsonify(
        [
            {
                "id": r.id,
                "account_id": str(r.account_id),
                "rule": r.rule,
                "amount": str(r.amount) if r.amount is not None else None,
                "metadata": r.metadata,
                "detected_at": r.detected_at.isoformat(),
            }
            for r in rows
        ]
    ), 200
