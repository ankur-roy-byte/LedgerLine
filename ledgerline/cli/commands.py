"""Custom Flask CLI commands.

    flask events:replay <aggregate_id>      # reconstruct & print an aggregate
    flask projections:rebuild <name>        # truncate + replay one projection
    flask snapshots:create                  # snapshot Account aggregates

``projections:rebuild`` is the payoff of event sourcing: a buggy or new
projection is fixed by throwing the read model away and replaying the event store
— the events are the source of truth, the read models are disposable.
"""
from __future__ import annotations

import uuid

import click
from sqlalchemy import delete, select, update

from ledgerline.domain.aggregates import Account
from ledgerline.extensions import db
from ledgerline.infrastructure.db.models import (
    AccountBalanceModel,
    CardStateModel,
    CustomerAccountModel,
    CustomerProfileModel,
    EventModel,
    OutboxModel,
    SuspiciousActivityModel,
    TransactionHistoryModel,
)
from ledgerline.infrastructure.event_store.postgres_event_store import PostgresEventStore
from ledgerline.infrastructure.projections.factory import build_projection_runner

_PROJECTION_TABLES = {
    "account_balances": [AccountBalanceModel],
    "transaction_history": [TransactionHistoryModel],
    "suspicious_activity": [SuspiciousActivityModel],
    "customer_accounts": [CustomerAccountModel],
    "customer_profiles": [CustomerProfileModel],
    "card_state": [CardStateModel],
}


def register_cli(app) -> None:
    @app.cli.command("events:replay")
    @click.argument("aggregate_id")
    def events_replay(aggregate_id: str) -> None:
        """Replay an Account's events and print the reconstructed state."""
        store = PostgresEventStore(db.session)
        agg_id = uuid.UUID(aggregate_id)
        stream = store.load_stream(agg_id)
        if not stream:
            click.echo(f"No events for {aggregate_id}")
            return
        account = Account.load(agg_id, [se.event for se in stream])
        click.echo(f"Replayed {len(stream)} events for {aggregate_id}")
        for se in stream:
            click.echo(f"  v{se.aggregate_version:<4} {se.event_type} @ {se.event.occurred_at.isoformat()}")
        click.echo(f"State: version={account.version} balance={account.balance} frozen={account.is_frozen}")

    @app.cli.command("projections:rebuild")
    @click.argument("name")
    def projections_rebuild(name: str) -> None:
        """Truncate a projection and rebuild it from the entire event store."""
        if name not in _PROJECTION_TABLES:
            raise click.ClickException(
                f"Unknown projection '{name}'. Choose from: {', '.join(_PROJECTION_TABLES)}"
            )
        runner = build_projection_runner(app.config)
        projector = runner.projector(name)
        assert projector is not None

        for model in _PROJECTION_TABLES[name]:
            db.session.execute(delete(model))
        db.session.commit()
        click.echo(f"Truncated {name}; replaying event store...")

        store = PostgresEventStore(db.session)
        applied = 0
        for se in store.read_all():
            if se.event_type in projector.handles:
                projector.apply(db.session, se)
                applied += 1
                if applied % 500 == 0:
                    db.session.commit()
        db.session.commit()
        click.echo(f"Rebuilt '{name}' from {applied} relevant events.")

    @app.cli.command("snapshots:create")
    @click.option("--min-version", default=1, help="Only snapshot aggregates at/above this version")
    def snapshots_create(min_version: int) -> None:
        """Write a fresh snapshot for every Account aggregate (Phase 9)."""
        store = PostgresEventStore(db.session)
        ids = db.session.execute(
            select(EventModel.aggregate_id).where(EventModel.aggregate_type == "Account").distinct()
        ).scalars().all()
        count = 0
        for agg_id in ids:
            stream = store.load_stream(agg_id)
            if not stream:
                continue
            account = Account.load(agg_id, [se.event for se in stream])
            if account.version >= min_version:
                store.save_snapshot(agg_id, account.version, account.to_snapshot())
                count += 1
        db.session.commit()
        click.echo(f"Wrote {count} snapshots.")

    @app.cli.command("outbox:status")
    def outbox_status() -> None:
        """Show outbox lag: unpublished count and oldest pending age."""
        from datetime import datetime, timezone

        from sqlalchemy import func

        unpublished = db.session.execute(
            select(func.count()).select_from(OutboxModel).where(OutboxModel.published_at.is_(None))
        ).scalar()
        oldest = db.session.execute(
            select(func.min(OutboxModel.created_at)).where(OutboxModel.published_at.is_(None))
        ).scalar()
        age = (datetime.now(timezone.utc) - oldest).total_seconds() if oldest else 0
        click.echo(f"Unpublished: {unpublished}")
        click.echo(f"Oldest pending: {age:.1f}s")

    @app.cli.command("outbox:republish")
    @click.option("--from-id", type=int, required=True, help="Re-publish outbox rows with id >= this")
    @click.option("--yes-i-really-mean-it", is_flag=True, help="Required confirmation")
    def outbox_republish(from_id: int, yes_i_really_mean_it: bool) -> None:
        """DANGER: reset published_at to NULL so rows are re-delivered."""
        if not yes_i_really_mean_it:
            raise click.ClickException("Refusing without --yes-i-really-mean-it")
        result = db.session.execute(
            update(OutboxModel)
            .where(OutboxModel.id >= from_id)
            .values(published_at=None, attempts=0, last_error=None)
        )
        db.session.commit()
        click.echo(f"Reset {result.rowcount} outbox rows for re-publication.")
