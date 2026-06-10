"""Anti-money-laundering (AML) detection rules — pure domain code.

This policy has NO I/O. The suspicious-activity projector feeds it the minimal
state each rule needs (the triggering event plus a little rolling history) and
gets back zero or more findings. Keeping it pure means every rule is unit-tested
without a database, and the thresholds are explicit inputs rather than hidden
config reads.

Rules
-----
* ``LARGE_WITHDRAWAL`` — a single withdrawal above a per-currency threshold.
* ``RAPID_TRANSFERS`` — N+ outbound transfers within a sliding time window.
* ``ROUND_TRIP``     — A→B then B→A within 24h with matching amounts.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from ledgerline.domain.events import MoneyWithdrawn, TransferDebited
from ledgerline.domain.value_objects import Currency

RULE_LARGE_WITHDRAWAL = "LARGE_WITHDRAWAL"
RULE_RAPID_TRANSFERS = "RAPID_TRANSFERS"
RULE_ROUND_TRIP = "ROUND_TRIP"


@dataclass(frozen=True)
class SuspiciousFinding:
    account_id: uuid.UUID
    rule: str
    amount: Decimal | None
    detected_at: datetime
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TransferObservation:
    """A minimal record the projector keeps to evaluate cross-event rules."""

    transfer_id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    at: datetime


class SuspiciousActivityPolicy:
    def __init__(
        self,
        *,
        large_withdrawal_thresholds: dict[Currency, Decimal] | None = None,
        default_threshold: Decimal = Decimal("50000"),
        rapid_window: timedelta = timedelta(seconds=60),
        rapid_count: int = 5,
        round_trip_window: timedelta = timedelta(hours=24),
    ) -> None:
        self.thresholds = large_withdrawal_thresholds or {}
        self.default_threshold = default_threshold
        self.rapid_window = rapid_window
        self.rapid_count = rapid_count
        self.round_trip_window = round_trip_window

    # --- rule 1: large single withdrawal ---
    def check_large_withdrawal(self, event: MoneyWithdrawn) -> SuspiciousFinding | None:
        threshold = self.thresholds.get(event.currency, self.default_threshold)
        if event.amount > threshold:
            return SuspiciousFinding(
                account_id=event.aggregate_id,
                rule=RULE_LARGE_WITHDRAWAL,
                amount=event.amount,
                detected_at=event.occurred_at,
                metadata={
                    "threshold": str(threshold),
                    "currency": event.currency.value,
                    "destination": event.destination,
                },
            )
        return None

    # --- rule 2: rapid outbound transfers (sliding window) ---
    def check_rapid_transfers(
        self, event: TransferDebited, recent_outbound: list[datetime]
    ) -> SuspiciousFinding | None:
        """``recent_outbound`` are the timestamps of this account's prior
        outbound transfers (most recent first or any order). Including the
        current event, if ``rapid_count`` fall within ``rapid_window`` → flag.
        """
        window_start = event.occurred_at - self.rapid_window
        in_window = [t for t in recent_outbound if t >= window_start]
        in_window.append(event.occurred_at)
        if len(in_window) >= self.rapid_count:
            return SuspiciousFinding(
                account_id=event.aggregate_id,
                rule=RULE_RAPID_TRANSFERS,
                amount=event.amount,
                detected_at=event.occurred_at,
                metadata={
                    "count": len(in_window),
                    "window_seconds": int(self.rapid_window.total_seconds()),
                },
            )
        return None

    # --- rule 3: round-trip A→B→A with matching amount ---
    def check_round_trip(
        self, event: TransferDebited, recent_inbound: list[TransferObservation]
    ) -> SuspiciousFinding | None:
        """``recent_inbound`` are transfers *into* this account (i.e. where this
        account was the destination). A round trip is when we now send the same
        amount back to a counterparty that recently sent it to us, within 24h.
        """
        window_start = event.occurred_at - self.round_trip_window
        for obs in recent_inbound:
            if (
                obs.from_account_id == event.counterparty_id
                and obs.amount == event.amount
                and obs.at >= window_start
            ):
                return SuspiciousFinding(
                    account_id=event.aggregate_id,
                    rule=RULE_ROUND_TRIP,
                    amount=event.amount,
                    detected_at=event.occurred_at,
                    metadata={
                        "counterparty": str(event.counterparty_id),
                        "inbound_transfer_id": str(obs.transfer_id),
                        "outbound_transfer_id": str(event.transfer_id),
                    },
                )
        return None
