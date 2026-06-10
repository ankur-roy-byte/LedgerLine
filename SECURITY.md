# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | ✅        |

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Email
`ankurroy1729@gmail.com` with:

- a description of the issue and its impact,
- steps to reproduce (PoC if possible),
- affected version/commit.

You'll get an acknowledgement within 72 hours and a fix or mitigation timeline
after triage. Coordinated disclosure is appreciated — give us a reasonable
window before going public.

## Security design notes

LedgerLine handles money-like data, so several controls are built in:

- **Authentication** — JWT bearer tokens (Flask-JWT-Extended); passwords stored
  with `werkzeug` PBKDF2 hashes, never in plaintext.
- **Authorization** — role claims enforced via `@require_role` on privileged
  routes (e.g. freeze/unfreeze).
- **Idempotency** — mutating endpoints accept `Idempotency-Key`; replays return
  the stored response instead of repeating side effects.
- **Rate limiting** — auth and AI endpoints are throttled to blunt brute-force
  and abuse.
- **AI SQL sandbox** — the LLM tool can only run `SELECT` against three
  projection tables, under a least-privilege DB role (`GRANT SELECT` only), with
  a forced `LIMIT` and a statement timeout. Non-SELECT statements never execute.
- **Input validation** — all request bodies validated by Marshmallow schemas.
- **No secrets in the repo** — configuration is environment-driven; the app
  refuses to boot in production with default secrets.
- **Hardened transport** — security headers (HSTS, CSP, `X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`) on every response.
- **Least privilege containers** — images run as a non-root user.
- **Supply chain** — pinned dependencies; CI runs `pip-audit` and `bandit`.

## Hardening checklist for deployment

- [ ] Set strong, unique `SECRET_KEY` and `JWT_SECRET_KEY`.
- [ ] Create the dedicated read-only DB role (see `docker/init-readonly-role.sql`).
- [ ] Terminate TLS in front of the app (reverse proxy / load balancer).
- [ ] Restrict `CORS_ORIGINS` to known front-ends.
- [ ] Run behind a process manager with the provided `gunicorn.conf.py`.
- [ ] Ship logs (JSON) and scrape `/metrics`.
