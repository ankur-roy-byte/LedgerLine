-- Dedicated least-privilege role for the LLM read-only SQL tool (Phase 8).
-- Runs once at container init. The LLM can ONLY SELECT from the projection
-- tables — never the event store, never anything mutating.

CREATE ROLE ledger_ro LOGIN PASSWORD 'ledger_ro';

-- Can connect and look, nothing else.
GRANT CONNECT ON DATABASE ledger TO ledger_ro;
GRANT USAGE ON SCHEMA public TO ledger_ro;

-- Grants are applied after Flask-Migrate creates the tables. We pre-authorize
-- SELECT on future tables in public, then the app tightens it at boot to only
-- the three projection tables (see infrastructure/llm/anthropic_client.py docs).
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO ledger_ro;

-- Explicitly deny everything else: ledger_ro inherits no write privileges and
-- is never granted INSERT/UPDATE/DELETE/TRUNCATE anywhere.
