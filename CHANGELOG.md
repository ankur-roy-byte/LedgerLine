# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-06-03

### Added
- Event-sourced `Account` aggregate with strict invariants (no negative balance,
  frozen accounts can't withdraw, immutable currency).
- Append-only PostgreSQL event store with optimistic concurrency
  (`UNIQUE(aggregate_id, aggregate_version)`) and snapshots.
- CQRS read side: `account_balances`, `transaction_history`, and
  `suspicious_activity` projections built by Redis Streams projection workers.
- Transfer **saga** with compensation (refund on failed credit) and idempotency.
- Command/query buses, unit of work, and a clean ports/adapters layout.
- HTTP API (auth, accounts, transactions, transfers, reports, audit) with JWT,
  Marshmallow validation, and idempotency keys.
- Time travel: `GET /accounts/{id}/state-at` and `GET /accounts/{id}/events`.
- CLI: `events:replay`, `projections:rebuild`, `snapshots:create`.
- AI endpoint (`POST /ai/ask`) — read-only, sandboxed natural-language queries.
- Observability: structlog with correlation ids, Prometheus `/metrics`.
- Security hardening: rate limiting, security headers, production secret checks,
  least-privilege DB role for the AI tool.
- Docker Compose stack, Alembic migrations, and CI (lint, type-check, tests,
  `pip-audit`, `bandit`).

[Unreleased]: https://github.com/ankur-roy-byte/ledgerline/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ankur-roy-byte/ledgerline/releases/tag/v0.1.0
