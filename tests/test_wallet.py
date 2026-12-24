import pytest
from helpers import recharge, register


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


async def test_wallet_transactions_list(client):
    _, headers = await register(client, "buyer01")
    await recharge(client, headers, "100.00")

    resp = await client.get("/api/v1/wallet/transactions", headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 1
    tx = data["items"][0]
    assert tx["type"] == "recharge"
    assert tx["amount"] == "100.00"
    assert tx["balance_after"] == "100.00"


async def test_wallet_transactions_filter_and_isolation(client):
    _, alice = await register(client, "buyer01")
    _, bob = await register(client, "buyer02")
    await recharge(client, alice, "100.00")
    await recharge(client, alice, "50.00")
    await recharge(client, bob, "10.00")

    # 按时间倒序：最新一笔在前
    data = (await client.get("/api/v1/wallet/transactions", headers=alice)).json()["data"]
    assert data["total"] == 2
    assert data["items"][0]["balance_after"] == "150.00"

    # 类型筛选
    recharge_only = (
        await client.get("/api/v1/wallet/transactions?type=recharge", headers=alice)
    ).json()["data"]
    assert recharge_only["total"] == 2
    payment_only = (
        await client.get("/api/v1/wallet/transactions?type=payment", headers=alice)
    ).json()["data"]
    assert payment_only["total"] == 0

    # 只能看到自己的流水
    bob_data = (await client.get("/api/v1/wallet/transactions", headers=bob)).json()["data"]
    assert bob_data["total"] == 1
    assert bob_data["items"][0]["amount"] == "10.00"


async def test_wallet_transactions_bad_type_and_auth(client):
    _, headers = await register(client, "buyer01")
    assert (
        await client.get("/api/v1/wallet/transactions?type=abc", headers=headers)
    ).status_code == 422
    assert (await client.get("/api/v1/wallet/transactions")).status_code == 401
