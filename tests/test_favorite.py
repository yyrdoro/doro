from helpers import create_item, db_exec, register


async def test_favorite_and_idempotent(client):
    _, seller = await register(client, "seller01")
    _, buyer = await register(client, "buyer01")
    item = await create_item(client, seller)

    first = await client.post(f"/api/v1/items/{item['id']}/favorite", headers=buyer)
    assert first.status_code == 200
    assert first.json()["data"]["is_favorited"] is True
    assert first.json()["data"]["favorite_count"] == 1

    again = await client.post(f"/api/v1/items/{item['id']}/favorite", headers=buyer)
    assert again.status_code == 200
    assert again.json()["data"]["favorite_count"] == 1   # 不重复计数


async def test_seller_can_favorite_own_item(client):
    _, seller = await register(client, "seller01")
    item = await create_item(client, seller)

    resp = await client.post(f"/api/v1/items/{item['id']}/favorite", headers=seller)
    assert resp.status_code == 200
    assert resp.json()["data"]["is_favorited"] is True


async def test_unfavorite_is_idempotent(client):
    _, seller = await register(client, "seller01")
    _, buyer = await register(client, "buyer01")
    item = await create_item(client, seller)
    await client.post(f"/api/v1/items/{item['id']}/favorite", headers=buyer)

    first = await client.delete(f"/api/v1/items/{item['id']}/favorite", headers=buyer)
    assert first.status_code == 200
    assert first.json()["data"]["favorite_count"] == 0

    again = await client.delete(f"/api/v1/items/{item['id']}/favorite", headers=buyer)
    assert again.status_code == 200
    assert again.json()["data"]["is_favorited"] is False


async def test_favorite_sold_item_rejected(client):
    _, seller = await register(client, "seller01")
    _, buyer = await register(client, "buyer01")
    item = await create_item(client, seller)
    db_exec("UPDATE item SET status='sold' WHERE id=%s", (item["id"],))

    resp = await client.post(f"/api/v1/items/{item['id']}/favorite", headers=buyer)
    assert resp.status_code == 409


async def test_favorite_list_keeps_deleted_item(client):
    _, seller = await register(client, "seller01")
    _, buyer = await register(client, "buyer01")
    item = await create_item(client, seller, title="会被删的商品")
    await client.post(f"/api/v1/items/{item['id']}/favorite", headers=buyer)

    db_exec("UPDATE item SET deleted_at=NOW() WHERE id=%s", (item["id"],))

    resp = await client.get("/api/v1/favorites", headers=buyer)
    data = resp.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["is_deleted"] is True
    assert data["items"][0]["title"] == "会被删的商品"


async def test_favorite_list_isolation(client):
    _, seller = await register(client, "seller01")
    _, buyer = await register(client, "buyer01")
    _, other = await register(client, "other01")
    item = await create_item(client, seller)
    await client.post(f"/api/v1/items/{item['id']}/favorite", headers=buyer)

    other_list = await client.get("/api/v1/favorites", headers=other)
    assert other_list.json()["data"]["total"] == 0
