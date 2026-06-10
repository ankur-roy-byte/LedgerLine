"""E2E transfer + saga flow (requires Postgres + Redis)."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.e2e


def _account(client, auth):
    return client.post("/accounts/", json={"currency": "INR"}, headers=auth).get_json()["account_id"]


def _fund(client, auth, account_id, amount, key):
    client.post(
        f"/accounts/{account_id}/deposits/",
        json={"amount": amount, "source": "x"},
        headers={**auth, "Idempotency-Key": key},
    )


def test_transfer_completes_and_moves_money(client, auth, drain):
    a = _account(client, auth)
    b = _account(client, auth)
    _fund(client, auth, a, "1000", "f-a")
    drain()

    resp = client.post(
        "/transfers/",
        json={"from_account_id": a, "to_account_id": b, "amount": "400"},
        headers={**auth, "Idempotency-Key": "t-1"},
    )
    assert resp.status_code == 202
    transfer_id = resp.get_json()["transfer_id"]

    drain()  # runs the saga + projections

    status = client.get(f"/transfers/{transfer_id}", headers=auth).get_json()
    assert status["status"] == "COMPLETED"
    assert client.get(f"/accounts/{a}", headers=auth).get_json()["balance"] == "600.0000"
    assert client.get(f"/accounts/{b}", headers=auth).get_json()["balance"] == "400.0000"


def test_transfer_to_frozen_account_is_refunded(client, auth, drain):
    # Promote our user to compliance so we may freeze, via a direct token claim.
    from flask_jwt_extended import create_access_token

    a = _account(client, auth)
    b = _account(client, auth)
    _fund(client, auth, a, "1000", "f-a2")
    drain()

    admin = {"Authorization": f"Bearer {create_access_token(identity='admin', additional_claims={'role': 'compliance'})}"}
    assert client.post(f"/accounts/{b}/freeze", json={"reason": "hold"}, headers=admin).status_code == 200
    drain()

    resp = client.post(
        "/transfers/",
        json={"from_account_id": a, "to_account_id": b, "amount": "500"},
        headers={**auth, "Idempotency-Key": "t-2"},
    )
    transfer_id = resp.get_json()["transfer_id"]
    drain()

    assert client.get(f"/transfers/{transfer_id}", headers=auth).get_json()["status"] == "FAILED"
    assert client.get(f"/accounts/{a}", headers=auth).get_json()["balance"] == "1000.0000"
