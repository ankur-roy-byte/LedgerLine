"""Scheduled command dispatcher.

    python -m ledgerline.interfaces.workers.scheduler_dispatcher

Polls ``scheduled_commands`` for due work, reconstructs each command from its
type + JSON payload, and runs it through the command bus. Claims use SKIP LOCKED;
failures back off and retry up to 5 attempts then go to FAILED.
"""
from __future__ import annotations

import os
import signal
import socket
import time
import uuid
from decimal import Decimal

from ledgerline import create_app
from ledgerline.domain.commands import InitiateTransfer
from ledgerline.domain.commands.card_commands import ReleaseExpiredHold
from ledgerline.extensions import db
from ledgerline.infrastructure.scheduler.postgres_scheduler import PostgresScheduler
from ledgerline.logging import get_logger

log = get_logger("worker.scheduler")
_running = True

# command_type -> reconstruct a command instance from its JSON payload
SCHEDULABLE = {
    "ReleaseExpiredHold": lambda p: ReleaseExpiredHold(auth_id=uuid.UUID(p["auth_id"])),
    "InitiateTransfer": lambda p: InitiateTransfer(
        from_account_id=uuid.UUID(p["from_account_id"]),
        to_account_id=uuid.UUID(p["to_account_id"]),
        amount=Decimal(str(p["amount"])),
    ),
}


def _stop(*_a):
    global _running
    _running = False


def main() -> None:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    poll_ms = int(os.getenv("SCHEDULER_POLL_INTERVAL_MS", "1000"))
    worker_id = f"{socket.gethostname()}-{os.getpid()}"

    app = create_app()
    with app.app_context():
        container = app.extensions["container"]
        scheduler = PostgresScheduler(db.session)
        bus = container.command_bus(db.session)
        log.info("scheduler_dispatcher_started", worker=worker_id)

        while _running:
            scheduler.reclaim_stale()
            rows = scheduler.claim_due(worker_id=worker_id)
            for row in rows:
                factory = SCHEDULABLE.get(row.command_type)
                try:
                    if factory is None:
                        raise ValueError(f"Unknown scheduled command {row.command_type}")
                    bus.dispatch(factory(row.payload))
                    scheduler.mark_executed(row)
                except Exception as exc:
                    db.session.rollback()
                    scheduler.mark_failure(row, str(exc))
                    log.error("scheduled_command_failed", id=row.id, error=str(exc))
            db.session.remove()
            if not rows:
                time.sleep(poll_ms / 1000)
        log.info("scheduler_dispatcher_stopped")


if __name__ == "__main__":
    main()
