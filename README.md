# LedgerLine

An **event-sourced banking microservice** in Flask, demonstrating CQRS, the saga
pattern, and a safe natural-language (LLM) query interface. Nothing is ever
updated — every deposit, withdrawal, transfer, freeze is an **immutable event**
appended to an event store. Balances and reports are **projections** derived from
those events.

> Built phase by phase. The domain layer is pure Python with **zero framework
> imports** — that is the central architectural rule, enforced by mypy and proven
> by a test that asserts no framework leaks into `domain/`.

---

## Why these choices

- **Why event sourcing?** Banking is the textbook case: every transaction must be
  auditable, reversible, and explainable. Storing only the current balance throws
  away *how* you got there. Here the event log is the source of truth and you can
  reconstruct an account's state at any past instant (`GET /accounts/{id}/state-at`).
- **Why CQRS?** Writes (append events under strict invariants) and reads (latest
  balance, transaction history, fraud reports) have nothing in common. Separate
  models let each be optimal: the write side is an append-only event store; the
  read side is denormalized projection tables.
- **Why Flask?** Event sourcing doesn't benefit from an ORM-centric framework —
  there is no mutable ORM model at the core. Flask's **application factory +
  blueprints + extensions** compose cleanly with a layered architecture without
  imposing structure on the domain.

---

## Architecture

```
Client ──HTTP──▶ Flask API (gunicorn)
                  blueprints: auth, accounts, transactions, transfers, queries, ai
                       │ commands                       ▲ queries
                       ▼                                │
                 Application layer                      │
                 command bus · query bus · sagas · ports (Protocols)
                       │                                │
            append events (write)              read projections (read)
                       ▼                                │
      Event Store (Postgres, append-only)     Read Models (Postgres)
        events · snapshots                      account_balances
                       │ publish (after commit)  transaction_history
                       ▼                          suspicious_activity
                 Redis Streams ───▶ projection worker  ▲
                               └──▶ saga worker ────────┘
```

### Layers (dependencies point inward)

| Layer | Package | May import |
|---|---|---|
| Domain | `ledgerline/domain` | **nothing but stdlib** |
| Application | `ledgerline/application` | domain + ports |
| Infrastructure | `ledgerline/infrastructure` | application + domain + frameworks |
| Interfaces | `ledgerline/interfaces`, `cli` | everything (entry points) |

The composition root (`ledgerline/container.py`) is the only place that wires
concrete adapters (Postgres/Redis/Anthropic) to the ports.

---

## Tech stack

Flask 3 · Gunicorn · PostgreSQL 15 · SQLAlchemy 2 (Flask-SQLAlchemy 3) ·
Alembic (Flask-Migrate) · Redis Streams · Marshmallow 3 · Flask-JWT-Extended ·
structlog · prometheus-flask-exporter · pytest/factory-boy · Docker Compose.

---

## Quick start

```bash
cp .env.example .env          # fill in ANTHROPIC_API_KEY for the AI endpoint
docker compose up --build     # api, db, redis, worker-projections, worker-saga
# the api container runs `flask db upgrade` then gunicorn

# health
curl localhost:5000/health
```

Without Docker (needs local Postgres + Redis):

```bash
pip install -r requirements-dev.txt
flask --app wsgi:app db upgrade
flask --app wsgi:app run
python -m ledgerline.interfaces.workers.projection_worker   # separate shell
python -m ledgerline.interfaces.workers.saga_worker         # separate shell
```

---

## API

```
POST /auth/register {email,password}              POST /auth/login {email,password} → {access_token}

POST /accounts/ {currency} → {account_id}
POST /accounts/{id}/deposits/ {amount,source}     POST /accounts/{id}/withdrawals/ {amount,destination}
POST /accounts/{id}/freeze {reason}               POST /accounts/{id}/unfreeze
POST /transfers/ {from_account_id,to_account_id,amount} → {transfer_id, status:INITIATED}

GET  /accounts/{id}                  → balance (projection)
GET  /accounts/{id}/transactions     ?from&to&kind&limit (projection)
GET  /transfers/{id}                 → saga status
GET  /reports/suspicious             ?from&to&rule&account_id (projection)
GET  /accounts/{id}/events           → raw event log (audit)
GET  /accounts/{id}/state-at?at=ISO  → reconstructed historical state (time travel)
POST /ai/ask {question}              → {answer, queries_used, rows_sampled}

GET  /health   GET /metrics   GET /debug/context
```

All endpoints are JWT-protected except `/auth/*`, `/health`, `/metrics`. Mutating
endpoints accept an `Idempotency-Key` header.

---

## How concurrency, consistency, and transfers work

- **Concurrent writes** to one account → optimistic concurrency via the
  `UNIQUE (aggregate_id, aggregate_version)` constraint. The command bus retries
  the command (reload + reapply) on `ConcurrencyError`.
- **Projections stay in sync** via Redis Streams consumer groups; each projector
  is idempotent (`last_event_seq` or a unique `event_id`), so redelivery and
  crash-recovery (`XAUTOCLAIM` of the pending list) never double-count.
- **A buggy projection** is fixed by `flask projections:rebuild <name>` — truncate
  and replay from the event store. Possible *because* events are the truth.
- **Transfers** use a saga, not 2PC: `InitiateTransfer` debits the source and emits
  `TransferDebited`; the saga worker reacts by crediting the destination
  (`TransferCompleted`) or, if that's rejected (frozen/currency/missing),
  refunding the source (`TransferFailed`). Each step is one local transaction;
  every step is idempotent.

---

## CLI

```bash
flask events:replay <account_id>        # reconstruct & print an aggregate
flask projections:rebuild account_balances | transaction_history | suspicious_activity
flask snapshots:create                  # snapshot Account aggregates (read speed)
flask outbox:status                     # outbox lag (unpublished count + oldest age)
flask outbox:republish --from-id N --yes-i-really-mean-it   # re-deliver from id N
```

## Operational runbook

### What to do if outbox lag spikes

The outbox publisher drains `events` → Redis Streams. If `flask outbox:status`
(or the `ledgerline_outbox_unpublished_count` / `..._oldest_unpublished_seconds`
gauges) shows a growing backlog:

1. **Check the publisher is alive** — `docker compose ps outbox-publisher`,
   look at its logs. Restart it if it died; it resumes safely (SKIP LOCKED).
2. **Check Redis** — if Redis is down, rows accumulate with `attempts > 0` and a
   `last_error`. Restore Redis; the backlog drains automatically.
3. **Scale out** — run more `outbox-publisher` replicas; `SKIP LOCKED` lets them
   share the backlog without double-publishing.
4. **Stuck rows** — inspect rows with high `attempts`. If a poison message is
   blocking nothing (each row is independent), it just retries; fix the cause.
5. **Re-deliver after an incident** — if a consumer group lost data, reset
   delivery with `flask outbox:republish --from-id <id> --yes-i-really-mean-it`.
   Consumers are idempotent on `event_id`, so re-delivery is safe.

---

## Testing

```bash
pytest -m domain     # pure domain — runs in milliseconds, no infra
pytest               # + application tests (in-memory adapters); integration/e2e auto-skip
TEST_DATABASE_URL=... TEST_REDIS_URL=... pytest -m "integration or e2e"
```

- **Domain tests** prove invariants with zero framework — the most important suite.
- **Application tests** use in-memory fakes (`tests/fakes/`) with the *real*
  domain, repository, command bus, and saga.
- **Integration/e2e** spin up real Postgres + Redis and drive HTTP.

This repo was scaffolded and **verified locally for the domain + application
layers** (35 tests pass; domain proven framework-free). The Postgres/Redis-bound
tests and runtime are written to run via Docker/CI — they are build-verified, not
run-verified, in the scaffolding environment.

---

## What each phase taught

0. **Scaffolding** — the application factory means config is a constructor arg, so
   tests build isolated apps. `/debug/context` shows application vs request context.
1. **Pure domain** — aggregates/events/policies with no framework; invariants are
   enforced in one place and tested in milliseconds.
2. **Event store + repository** — append-only persistence, optimistic concurrency,
   snapshot + replay loading, all behind an `IEventStore` port.
3. **Command bus + write side** — blueprints, Marshmallow, JWT, and an idempotency
   decorator backed by Redis `SET NX`.
4. **Message bus + projections** — Redis Streams consumer groups; read endpoints
   serve projections, never replay.
5. **Saga** — a multi-aggregate transfer with compensation and idempotency.
6. **Time travel + audit** — historical state reconstruction and rebuild CLIs.
7. **Suspicious activity** — pure-domain AML rules driven by a projector.
8. **LLM extension** — a tool-using agent constrained to read-only SQL on three
   projection tables, under a least-privilege DB role, with auditing.
9. **Hardening** — gunicorn, Prometheus `/metrics`, structlog correlation ids
   (carried through Redis Streams), rate limiting, CORS, security headers, snapshots.

---

## Interview talking points

1. *Why event sourcing here?* Auditability/reversibility/explainability are
   first-class in banking; current-balance-only loses history.
2. *Why CQRS?* Read and write access patterns diverge; one model for both is slow
   and buggy.
3. *Concurrent writes?* `(aggregate_id, aggregate_version)` unique constraint +
   command retry.
4. *Projections in sync?* Consumer groups + idempotent projectors tracking
   `last_event_seq`; crashed worker resumes from the pending list.
5. *Buggy projection?* `projections:rebuild` truncates and replays.
6. *Transfers without distributed transactions?* A saga of local transactions with
   compensating events.
7. *Why a pure domain?* Millisecond tests, business logic that outlives frameworks,
   testable without infrastructure.
8. *Why Flask?* Factory + blueprints + extensions fit the layered architecture
   without imposing structure on the domain.

---

## Known simplifications & stretch goals

- **Publish-after-commit** (not a transactional outbox): there's a tiny window
  between DB commit and Redis publish. The outbox pattern (stretch goal) closes it
  for true at-least-once. Projectors being idempotent already tolerate duplicates.
- **Read side touches the ORM read models directly** in query handlers — a
  deliberate CQRS read-side shortcut (the strict purity rule applies to `domain/`).
- **AI tool errors are fed back to the model** so it can self-correct within the
  iteration cap, in addition to hard validation; non-SELECT statements never run.
- Other stretch goals: Kafka instead of Redis Streams, gRPC, FX/multi-currency
  transfers, monthly PDF statements via replay, HTMX UI.

---

## Knowledge graph (graphify)

This codebase ships with a [graphify](https://graphify.net/) knowledge graph so an
AI assistant can navigate the architecture (god nodes, cross-layer edges) cheaply:

```bash
pip install graphifyy && graphify install
graphify ./ledgerline          # outputs to graphify-out/ (graph.html, graph.json, GRAPH_REPORT.md)
```

In Claude Code, ask questions with `/graphify query "how does a transfer flow through the layers?"`.
