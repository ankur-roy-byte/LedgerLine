# Contributing to LedgerLine

Thanks for your interest. This project doubles as a reference implementation of
event sourcing + CQRS in Flask, so contributions that keep the architecture
clean are especially welcome.

## Ground rules

1. **The domain layer stays pure.** `ledgerline/domain/` must not import Flask,
   SQLAlchemy, Redis, Marshmallow, or any other framework. CI enforces this.
2. **Dependencies point inward**: interfaces → infrastructure → application →
   domain. Never the other way.
3. **Add tests.** Domain changes need domain tests; new endpoints need
   integration/e2e tests.

## Local setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install
docker compose up -d db redis
flask --app wsgi:app db upgrade
```

## Before you push

```bash
make fmt         # black + ruff --fix
make lint        # ruff
make typecheck   # mypy (strict on domain/)
make test        # pytest
```

Or just let `pre-commit` and CI catch it.

## Commit style

Conventional commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`,
`ci:`, `build:`). Keep the subject under ~72 chars, imperative mood.

## Pull requests

- Keep them focused and small where possible.
- Describe the *why*, not just the *what*.
- Make sure CI is green.
