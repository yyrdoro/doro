import pytest
from helpers import create_item, db_exec, db_one, register


async def test_create_item_ok(client):
    _, headers = await register(client, "seller01")
    resp = await client.post(
        "/api/v1/items", headers=headers,
        json={"title": "九成新 iPad", "price": "1999.00", "category_id": 1},
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["price"] == "1999.00"           # 金额是字符串
    assert data["status"] == "on_sale"
    assert data["stock"] == 1
    assert data["created_at"]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "x", "price": "10.00", "category_id": 1},            # 标题太短
        {"title": "正常标题", "price": "0", "category_id": 1},          # 价格 0
        {"title": "正常标题", "price": "1.234", "category_id": 1},      # 三位小数
        {"title": "正常标题", "price": "10.00", "category_id": 0},      # 分类非法
    ],
)
async def test_create_item_rejects_bad_input(client, payload):
    _, headers = await register(client, "seller01")
    resp = await client.post("/api/v1/items", headers=headers, json=payload)
    assert resp.status_code == 422


async def test_create_item_requires_login(client):
    resp = await client.post("/api/v1/items", json={"title": "标题", "price": "1.00", "category_id": 1})
    assert resp.status_code == 401


async def test_create_item_with_missing_category(client):
    _, headers = await register(client, "seller01")
    resp = await client.post(
        "/api/v1/items", headers=headers,
        json={"title": "正常标题", "price": "10.00", "category_id": 99999},
    )
    assert resp.status_code == 400
    assert resp.json()["message"] == "分类不存在"


async def test_list_items_filters(client):
    _, headers = await register(client, "seller01")
    await create_item(client, headers, title="iPad", price="1999.00", category_id=1)
    await create_item(client, headers, title="教材", price="25.00", category_id=2)

    all_items = await client.get("/api/v1/items")
    assert all_items.json()["data"]["total"] == 2

    by_cat = await client.get("/api/v1/items?category_id=2")
    assert by_cat.json()["data"]["total"] == 1

    by_price = await client.get("/api/v1/items?min_price=100&max_price=5000")
    assert by_price.json()["data"]["total"] == 1

    by_kw = await client.get("/api/v1/items?keyword=iPad")
    assert by_kw.json()["data"]["total"] == 1


async def test_list_items_sort_and_invalid_sort(client):
    _, headers = await register(client, "seller01")
    await create_item(client, headers, title="贵的商品", price="999.00")
    await create_item(client, headers, title="便宜", price="1.00")

    asc = await client.get("/api/v1/items?sort=price_asc")
    prices = [i["price"] for i in asc.json()["data"]["items"]]
    assert prices == sorted(prices)

    # 非法 sort 回落默认，不报错、不注入
    weird = await client.get("/api/v1/items?sort=price%3B%20DROP%20TABLE%20item--")
    assert weird.status_code == 200


async def test_list_items_rejects_bad_params(client):
    resp = await client.get("/api/v1/items?page_size=1000")
    assert resp.status_code == 422

    resp = await client.get("/api/v1/items?min_price=5000&max_price=100")
    assert resp.status_code == 400


async def test_item_detail_for_guest_and_view_count(client):
    _, headers = await register(client, "seller01")
    item = await create_item(client, headers)

    first = await client.get(f"/api/v1/items/{item['id']}")
    assert first.status_code == 200
    body = first.json()["data"]
    assert body["is_favorited"] is False
    assert body["seller_nickname"] == "seller01"
    assert body["view_count"] == 1

    second = await client.get(f"/api/v1/items/{item['id']}")
    assert second.json()["data"]["view_count"] == 2


async def test_item_detail_not_found(client):
    resp = await client.get("/api/v1/items/99999999")
    assert resp.status_code == 404


async def test_update_item_partial_and_whitelist(client):
    _, headers = await register(client, "seller01")
    item = await create_item(client, headers, title="原标题", price="100.00")

    resp = await client.put(
        f"/api/v1/items/{item['id']}", headers=headers,
        json={"title": "新标题", "status": "sold", "seller_id": 999, "stock": 5},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["title"] == "新标题"
    assert data["price"] == "100.00"     # 没传就不改
    assert data["status"] == "on_sale"   # 白名单外字段被忽略
    assert data["seller_id"] != 999
    assert data["stock"] == 1


async def test_update_item_forbidden_for_others(client):
    _, seller_headers = await register(client, "seller01")
    _, other_headers = await register(client, "other01")
    item = await create_item(client, seller_headers)

    resp = await client.put(f"/api/v1/items/{item['id']}", headers=other_headers, json={"title": "偷改"})
    assert resp.status_code == 403


async def test_update_item_rejected_when_sold(client):
    _, headers = await register(client, "seller01")
    item = await create_item(client, headers)
    db_exec("UPDATE item SET status='sold' WHERE id=%s", (item["id"],))

    resp = await client.put(f"/api/v1/items/{item['id']}", headers=headers, json={"title": "改已售"})
    assert resp.status_code == 409


async def test_delete_item_is_soft_and_owner_only(client):
    _, headers = await register(client, "seller01")
    _, other_headers = await register(client, "other01")
    item = await create_item(client, headers)

    assert (await client.delete(f"/api/v1/items/{item['id']}", headers=other_headers)).status_code == 403
    assert (await client.delete(f"/api/v1/items/{item['id']}", headers=headers)).status_code == 200
    assert (await client.get(f"/api/v1/items/{item['id']}")).status_code == 404
    # 软删：行还在，但 deleted_at 有值
    row = db_one("SELECT id, deleted_at FROM item WHERE id=%s", (item["id"],))
    assert row is not None and row[1] is not None


async def test_categories_list(client):
    resp = await client.get("/api/v1/categories")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert isinstance(data, list)
    if data:
        assert {"id", "name", "parent_id", "icon", "sort_order"} <= set(data[0].keys())


async def test_my_items_lists_all_statuses(client):
    _, seller = await register(client, "seller01")
    _, other = await register(client, "other01")
    first = await create_item(client, seller, title="在售商品")
    second = await create_item(client, seller, title="下架商品")
    await client.post(f"/api/v1/items/{second['id']}/off-shelf", headers=seller)

    resp = await client.get("/api/v1/items/mine", headers=seller)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 2
    assert {i["status"] for i in data["items"]} == {"on_sale", "off_shelf"}
    assert data["items"][0]["id"] == second["id"]  # 最新在前
    assert first["id"] != second["id"]

    assert (await client.get("/api/v1/items/mine", headers=other)).json()["data"]["total"] == 0
    assert (await client.get("/api/v1/items/mine")).status_code == 401


async def test_off_shelf_and_on_shelf(client):
    _, seller = await register(client, "seller01")
    _, other = await register(client, "other01")
    item = await create_item(client, seller, title="下架测试商品")

    assert (await client.post(f"/api/v1/items/{item['id']}/off-shelf", headers=other)).status_code == 403
    resp = await client.post(f"/api/v1/items/{item['id']}/off-shelf", headers=seller)
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "off_shelf"

    # 下架后列表查不到
    listing = await client.get("/api/v1/items?keyword=下架测试商品")
    assert listing.json()["data"]["total"] == 0

    resp = await client.post(f"/api/v1/items/{item['id']}/on-shelf", headers=seller)
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "on_sale"

    listing = await client.get("/api/v1/items?keyword=下架测试商品")
    assert listing.json()["data"]["total"] == 1


async def test_off_shelf_rejected_when_locked(client):
    _, seller = await register(client, "seller01")
    item = await create_item(client, seller)
    db_exec("UPDATE item SET status='locked' WHERE id=%s", (item["id"],))

    resp = await client.post(f"/api/v1/items/{item['id']}/off-shelf", headers=seller)
    assert resp.status_code == 409
