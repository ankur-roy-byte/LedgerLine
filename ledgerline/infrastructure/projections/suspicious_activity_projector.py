"""Builds the ``suspicious_activity`` read model by running the pure-domain
``SuspiciousActivityPolicy`` over money-movement events.

The projector supplies the rolling history each cross-event rule needs (recent
outbound transfers for RAPID_TRANSFERS; recent inbound for ROUND_TRIP) by reading
``transaction_history``. The *decision* stays in the domain policy; the projector
only feeds it state and persists findings. Idempotent via unique (event_id, rule).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent
from ledgerline.domain.events import MoneyWithdrawn, TransferDebited
from ledgerline.domain.policies.suspicious_activity import (
    SuspiciousActivityPolicy,
    SuspiciousFinding,
    TransferObservation,
)
from ledgerline.infrastructure.db.models import SuspiciousActivityModel, TransactionHistoryModel


class SuspiciousActivityProjector:
    name = "suspicious_activity"
    handles = {"MoneyWithdrawn", "TransferDebited"}

    def __init__(self, policy: SuspiciousActivityPolicy) -> None:
        self._policy = policy

    def apply(self, session: Session, se: StoredEvent) -> None:
        event = se.event
        findings: list[SuspiciousFinding] = []

        if isinstance(event, MoneyWithdrawn):
            f = self._policy.check_large_withdrawal(event)
            if f:
                findings.append(f)

        if isinstance(event, TransferDebited):
            findings += self._transfer_rules(session, event)

        for finding in findings:
            self._persist(session, finding, event.event_id)

    # ------------------------------------------------------------------ #
    def _transfer_rules(self, session: Session, event: TransferDebited) -> list[SuspiciousFinding]:
        out: list[SuspiciousFinding] = []
        window_start = event.occurred_at - self._policy.rapid_window
        recent_outbound = session.execute(
            select(TransactionHistoryModel.occurred_at).where(
                TransactionHistoryModel.account_id == event.aggregate_id,
                TransactionHistoryModel.kind == "transfer_out",
                TransactionHistoryModel.occurred_at >= window_start,
                TransactionHistoryModel.event_id != event.event_id,
            )
        ).scalars().all()
        f = self._policy.check_rapid_transfers(event, recent_outbound=list(recent_outbound))
        if f:
            out.append(f)

        rt_start = event.occurred_at - self._policy.round_trip_window
        inbound_rows = session.execute(
            select(TransactionHistoryModel).where(
                TransactionHistoryModel.account_id == event.aggregate_id,
                TransactionHistoryModel.kind == "transfer_in",
                TransactionHistoryModel.occurred_at >= rt_start,
            )
        ).scalars().all()
        recent_inbound = [
            TransferObservation(
                transfer_id=r.transfer_id,
                from_account_id=r.counterparty,
                to_account_id=r.account_id,
                amount=r.amount,
                at=r.occurred_at,
            )
            for r in inbound_rows
            if r.counterparty is not None
        ]
        f = self._policy.check_round_trip(event, recent_inbound=recent_inbound)
        if f:
            out.append(f)
        return out

    def _persist(self, session: Session, finding: SuspiciousFinding, event_id) -> None:
        exists = session.execute(
            select(SuspiciousActivityModel.id).where(
                SuspiciousActivityModel.event_id == event_id,
                SuspiciousActivityModel.rule == finding.rule,
            )
        ).first()
        if exists is not None:
            return
        session.add(
            SuspiciousActivityModel(
                account_id=finding.account_id,
                rule=finding.rule,
                amount=finding.amount,
                metadata_=finding.metadata,
                detected_at=finding.detected_at,
                event_id=event_id,
            )
        )
