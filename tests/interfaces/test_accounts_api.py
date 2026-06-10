"""E2E account flow (requires Postgres + Redis)."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.e2e


def _open_account(client, auth):
    resp = client.post("/accounts/", json={"currency": "INR"}, headers=auth)
    assert resp.status_code == 201
    return resp.get_json()["account_id"]


def test_open_deposit_then_read_balance(client, auth, drain):
    account_id = _open_account(client, auth)

    resp = client.post(
        f"/accounts/{account_id}/deposits/",
        json={"amount": "1000.00", "source": "salary"},
        headers={**auth, "Idempotency-Key": "dep-1"},
    )
    assert resp.status_code == 202

    drain()  # let projections catch up

    resp = client.get(f"/accounts/{account_id}", headers=auth)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["balance"] == "1000.0000"
    assert body["is_frozen"] is False


def test_deposit_is_idempotent(client, auth, drain):
    account_id = _open_account(client, auth)
    headers = {**auth, "Idempotency-Key": "same-key"}
    body = {"amount": "500", "source": "x"}

    client.post(f"/accounts/{account_id}/deposits/", json=body, headers=headers)
    client.post(f"/accounts/{account_id}/deposits/", json=body, headers=headers)  # retry
    drain()

    resp = client.get(f"/accounts/{account_id}", headers=auth)
    assert resp.get_json()["balance"] == "500.0000"  # charged once


def test_overdraw_is_rejected(client, auth):
    account_id = _open_account(client, auth)
    resp = client.post(
        f"/accounts/{account_id}/withdrawals/",
        json={"amount": "10", "destination": "atm"},
        headers={**auth, "Idempotency-Key": "wd-1"},
    )
    assert resp.status_code == 422  # InsufficientFunds → 422


def test_unauthenticated_is_rejected(client):
    assert client.post("/accounts/", json={"currency": "INR"}).status_code == 401
