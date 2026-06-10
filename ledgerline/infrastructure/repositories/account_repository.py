"""Account repository — load via replay, save via append.

Loading: hydrate from the latest snapshot (if any), then replay only the events
that came after the snapshot. Saving: append the aggregate's pulled changes with
the expected version for optimistic concurrency, and write a fresh snapshot
whenever the version crosses a ``snapshot_every`` boundary.
"""
from __future__ import annotations

import uuid
from typing import Callable

from ledgerline.application.ports.event_store import EventMetadata, IEventStore
from ledgerline.domain.aggregates import Account
from ledgerline.domain.exceptions import AggregateNotFoundError

AGGREGATE_TYPE = "Account"

MetadataProvider = Callable[[], EventMetadata]


class AccountRepository:
    def __init__(
        self,
        event_store: IEventStore,
        *,
        snapshot_every: int = 100,
        metadata_provider: MetadataProvider | None = None,
    ) -> None:
        self._store = event_store
        self._snapshot_every = snapshot_every
        self._metadata_provider = metadata_provider

    def load(self, account_id: uuid.UUID) -> Account:
        account = self._load_or_none(account_id)
        if account is None:
            raise AggregateNotFoundError(f"Account {account_id} does not exist")
        return account

    def get_if_exists(self, account_id: uuid.UUID) -> Account | None:
        return self._load_or_none(account_id)

    def save(self, account: Account, *, metadata: EventMetadata | None = None) -> None:
        changes = account.pull_changes()
        if not changes:
            return
        expected_version = account.version - len(changes)
        if metadata is None and self._metadata_provider is not None:
            metadata = self._metadata_provider()
        self._store.append(
            AGGREGATE_TYPE, account.id, expected_version, changes, metadata=metadata
        )
        self._maybe_snapshot(account, expected_version)

    # ------------------------------------------------------------------ #
    def _load_or_none(self, account_id: uuid.UUID) -> Account | None:
        snapshot = self._store.load_snapshot(account_id)
        if snapshot is not None:
            account = Account.from_snapshot(
                account_id, snapshot.state, snapshot.aggregate_version
            )
            stored = self._store.load_stream(
                account_id, after_version=snapshot.aggregate_version
            )
        else:
            stored = self._store.load_stream(account_id)
            if not stored:
                return None
            account = Account(account_id)
        for se in stored:
            account.apply(se.event)
        return account

    def _maybe_snapshot(self, account: Account, expected_version: int) -> None:
        if not self._snapshot_every:
            return
        crossed = account.version // self._snapshot_every != expected_version // self._snapshot_every
        if crossed:
            self._store.save_snapshot(account.id, account.version, account.to_snapshot())
