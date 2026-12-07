"""收货地址模块的接口测试。"""

from helpers import create_address, register

ADDR = {
    "receiver": "张三",
    "phone": "13800138000",
    "province": "广东省",
    "city": "深圳市",
    "district": "南山区",
    "detail": "科技园路 1 号 101 室",
}


async def test_first_address_becomes_default(client):
    _, headers = await register(client, "buyer01")
    addr = await create_address(client, headers)
    assert addr["is_default"] is True
    assert addr["receiver"] == "测试收货人"


async def test_address_limit_is_five(client):
    _, headers = await register(client, "buyer01")
    for i in range(5):
        await create_address(client, headers, receiver=f"收货人{i}")

    resp = await client.post("/api/v1/addresses", headers=headers, json=ADDR)
    assert resp.status_code == 409
    assert "5" in resp.json()["message"]


async def test_invalid_phone_rejected(client):
    _, headers = await register(client, "buyer01")
    resp = await client.post("/api/v1/addresses", headers=headers, json={**ADDR, "phone": "12345"})
    assert resp.status_code == 422


async def test_list_puts_default_first(client):
    _, headers = await register(client, "buyer01")
    await create_address(client, headers, receiver="普通地址")
    await client.post("/api/v1/addresses", headers=headers, json={**ADDR, "is_default": True})

    resp = await client.get("/api/v1/addresses", headers=headers)
    data = resp.json()["data"]
    assert data[0]["is_default"] is True
    assert data[0]["receiver"] == "张三"


async def test_update_is_partial(client):
    _, headers = await register(client, "buyer01")
    addr = await create_address(client, headers)

    resp = await client.put(
        f"/api/v1/addresses/{addr['id']}", headers=headers, json={"receiver": "李四"}
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["receiver"] == "李四"
    assert data["phone"] == "13800138000"     # 没传就不改


async def test_set_default_moves_flag(client):
    _, headers = await register(client, "buyer01")
    first = await create_address(client, headers, receiver="甲某")
    second = await create_address(client, headers, receiver="乙某")
    assert first["is_default"] is True and second["is_default"] is False

    resp = await client.put(f"/api/v1/addresses/{second['id']}/default", headers=headers)
    assert resp.status_code == 200

    data = (await client.get("/api/v1/addresses", headers=headers)).json()["data"]
    assert [a["is_default"] for a in data].count(True) == 1
    assert data[0]["receiver"] == "乙某"


async def test_delete_default_promotes_another(client):
    _, headers = await register(client, "buyer01")
    first = await create_address(client, headers, receiver="甲某")
    await create_address(client, headers, receiver="乙某")

    resp = await client.delete(f"/api/v1/addresses/{first['id']}", headers=headers)
    assert resp.status_code == 200

    data = (await client.get("/api/v1/addresses", headers=headers)).json()["data"]
    assert len(data) == 1
    assert data[0]["is_default"] is True


async def test_address_isolation(client):
    _, owner = await register(client, "buyer01")
    _, stranger = await register(client, "buyer02")
    addr = await create_address(client, owner)

    assert (await client.delete(f"/api/v1/addresses/{addr['id']}", headers=stranger)).status_code == 404
    assert (
        await client.put(f"/api/v1/addresses/{addr['id']}", headers=stranger, json={"receiver": "偷改"})
    ).status_code == 404
    assert (await client.put(f"/api/v1/addresses/{addr['id']}/default", headers=stranger)).status_code == 404

    assert (await client.get("/api/v1/addresses", headers=stranger)).json()["data"] == []


async def test_address_requires_login(client):
    assert (await client.get("/api/v1/addresses")).status_code == 401
    assert (await client.post("/api/v1/addresses", json=ADDR)).status_code == 401
