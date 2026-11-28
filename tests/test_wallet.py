import pytest

from helpers import db_one, recharge, register


async def test_wallet_starts_at_zero(client):
    _, headers = await register(client, "buyer01")
    resp = await client.get("/api/v1/wallet", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"] == {"balance": "0.00", "frozen": "0.00"}


async def test_recharge_ok(client):
    _, headers = await register(client, "buyer01")
    data = await recharge(client, headers, "100.00")
    assert data["balance"] == "100.00"

    resp = await client.get("/api/v1/wallet", headers=headers)
    assert resp.json()["data"]["balance"] == "100.00"


async def test_recharge_idempotent_by_key(client):
    import uuid

    _, headers = await register(client, "buyer01")
    key = str(uuid.uuid4())
    h = {**headers, "Idempotency-Key": key}

    first = await client.post("/api/v1/wallet/recharge", headers=h, json={"amount": "100.00"})
    assert first.status_code == 200
    second = await client.post("/api/v1/wallet/recharge", headers=h, json={"amount": "100.00"})
    assert second.status_code == 200
    assert second.json()["data"]["transaction_id"] == first.json()["data"]["transaction_id"]
    assert second.json()["data"]["balance"] == "100.00"    # 没重复加钱


@pytest.mark.parametrize("amount", ["0", "-5", "50000.01", "1.234"])
async def test_recharge_rejects_bad_amount(client, amount):
    import uuid

    _, headers = await register(client, "buyer01")
    resp = await client.post(
        "/api/v1/wallet/recharge",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"amount": amount},
    )
    assert resp.status_code == 422


async def test_recharge_requires_idempotency_key(client):
    _, headers = await register(client, "buyer01")
    resp = await client.post("/api/v1/wallet/recharge", headers=headers, json={"amount": "10.00"})
    assert resp.status_code == 422
