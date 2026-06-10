"""Builds the default projection runner from app config (thresholds → policy)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Mapping

from ledgerline.domain.policies.suspicious_activity import SuspiciousActivityPolicy
from ledgerline.infrastructure.projections.account_balance_projector import (
    AccountBalanceProjector,
)
from ledgerline.infrastructure.projections.runner import ProjectionRunner
from ledgerline.infrastructure.projections.suspicious_activity_projector import (
    SuspiciousActivityProjector,
)
from ledgerline.infrastructure.projections.transaction_history_projector import (
    TransactionHistoryProjector,
)


def build_projection_runner(config: Mapping) -> ProjectionRunner:
    policy = SuspiciousActivityPolicy(
        default_threshold=Decimal(str(config["LARGE_WITHDRAWAL_THRESHOLD"])),
        rapid_window=timedelta(seconds=int(config["RAPID_TRANSFER_WINDOW_SECONDS"])),
        rapid_count=int(config["RAPID_TRANSFER_COUNT"]),
    )
    # Order matters only for shared-read rules; each projector is independently
    # idempotent, so re-running in any order converges.
    return ProjectionRunner(
        [
            AccountBalanceProjector(),
            TransactionHistoryProjector(),
            SuspiciousActivityProjector(policy),
        ]
    )
