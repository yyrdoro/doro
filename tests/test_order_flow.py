import uuid

from helpers import create_address, create_item, create_order, db_exec, db_one, recharge, register


async def _setup_pair(client):
    seller_user, seller = await register(client, "seller01")
    buyer_user, buyer = await register(client, "buyer01")
    item = await create_item(client, seller, price="100.00")
    return seller_user, seller, buyer_user, buyer, item


async def test_full_flow_completes(client):
    seller_user, seller, _buyer_user, buyer, item = await _setup_pair(client)

    order_resp = await create_order(client, buyer, item["id"])
    assert order_resp.status_code == 201
    order = order_resp.json()["data"]
    assert order["status"] == "pending_payment"
    assert order["amount"] == "100.00"

    # 商品被锁
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "locked"

    # 余额不足
    assert (await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)).status_code == 409
    # 订单状态没被改（事务回滚）
    assert db_one("SELECT status FROM orders WHERE id=%s", (order["id"],))[0] == "pending_payment"

    await recharge(client, buyer, "150.00")
    paid = await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)
    assert paid.status_code == 200
    assert paid.json()["data"]["balance"] == "50.00"

    shipped = await client.post(f"/api/v1/orders/{order['id']}/ship", headers=seller)
    assert shipped.status_code == 200

    confirmed = await client.post(f"/api/v1/orders/{order['id']}/confirm", headers=buyer)
    assert confirmed.status_code == 200
    assert confirmed.json()["data"]["status"] == "completed"
    assert confirmed.json()["data"]["seller_income"] == "100.00"

    # 终态：订单完成、商品已售、卖家到账
    assert db_one("SELECT status FROM orders WHERE id=%s", (order["id"],))[0] == "completed"
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "sold"
    assert str(db_one("SELECT balance FROM wallet WHERE user_id=%s", (seller_user["id"],))[0]) == "100.00"


async def test_order_is_idempotent(client):
    _, _seller, _, buyer, item = await _setup_pair(client)
    key = str(uuid.uuid4())

    first = await create_order(client, buyer, item["id"], key=key)
    second = await create_order(client, buyer, item["id"], key=key)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["data"]["order_no"] == second.json()["data"]["order_no"]
    assert db_one("SELECT COUNT(*) FROM orders")[0] == 1


async def test_cannot_buy_own_item(client):
    _, seller, _, _, item = await _setup_pair(client)
    resp = await create_order(client, seller, item["id"])
    assert resp.status_code == 400


async def test_second_buyer_blocked(client):
    _, _seller, _, buyer, item = await _setup_pair(client)
    _, other = await register(client, "buyer02")
    assert (await create_order(client, buyer, item["id"])).status_code == 201

    resp = await create_order(client, other, item["id"])
    assert resp.status_code == 409


async def test_cancel_unpaid_restores_item(client):
    _, _seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]

    resp = await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=buyer, json={"reason": "不想买了"})
    assert resp.status_code == 200
    assert resp.json()["data"]["refunded"] is False
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "on_sale"

    # 幂等
    again = await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=buyer, json={})
    assert again.status_code == 200


async def test_cancel_paid_refunds_buyer(client):
    _, _seller, buyer_user, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]
    await recharge(client, buyer, "150.00")
    await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)

    resp = await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=buyer, json={"reason": "买错了"})
    assert resp.status_code == 200
    assert resp.json()["data"]["refunded"] is True

    balance = db_one("SELECT balance FROM wallet WHERE user_id=%s", (buyer_user["id"],))[0]
    assert str(balance) == "150.00"
    assert db_one("SELECT status FROM payment WHERE order_id=%s", (order["id"],))[0] == "refunded"
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "on_sale"


async def test_expired_order_cannot_be_paid(client):
    _, _seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]
    await recharge(client, buyer, "150.00")
    db_exec("UPDATE orders SET expire_at = NOW() - INTERVAL 1 MINUTE WHERE id=%s", (order["id"],))

    resp = await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)
    assert resp.status_code == 409


async def test_ship_and_confirm_permissions(client):
    _, seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]

    assert (await client.post(f"/api/v1/orders/{order['id']}/ship", headers=buyer)).status_code == 404
    assert (await client.post(f"/api/v1/orders/{order['id']}/confirm", headers=seller)).status_code == 404
    assert (await client.get(f"/api/v1/orders/{order['id']}")).status_code == 401


async def test_order_detail_visibility(client):
    _, seller, _, buyer, item = await _setup_pair(client)
    _, stranger = await register(client, "stranger01")
    order = (await create_order(client, buyer, item["id"])).json()["data"]

    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=buyer)).status_code == 200
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=seller)).status_code == 200
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=stranger)).status_code == 404


async def test_order_lists_are_isolated(client):
    _, seller, _, buyer, item = await _setup_pair(client)
    await create_order(client, buyer, item["id"])

    mine = await client.get("/api/v1/orders", headers=buyer)
    assert mine.json()["data"]["total"] == 1

    sold = await client.get("/api/v1/orders/sold", headers=seller)
    assert sold.json()["data"]["total"] == 1

    seller_as_buyer = await client.get("/api/v1/orders", headers=seller)
    assert seller_as_buyer.json()["data"]["total"] == 0

    filtered = await client.get("/api/v1/orders?status=pending_payment", headers=buyer)
    assert filtered.json()["data"]["total"] == 1
    invalid = await client.get("/api/v1/orders?status=abc", headers=buyer)
    assert invalid.status_code == 422


async def test_auto_cancel_job_is_idempotent(client):
    from scripts.auto_cancel_expired import run_once

    _, _seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]
    db_exec("UPDATE orders SET expire_at = NOW() - INTERVAL 1 MINUTE WHERE id=%s", (order["id"],))

    cancelled, _ = await run_once()
    assert cancelled == 1
    assert db_one("SELECT status FROM orders WHERE id=%s", (order["id"],))[0] == "cancelled"
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "on_sale"

    # 再跑一次：不重复处理
    cancelled_again, _ = await run_once()
    assert cancelled_again == 0
    logs = db_one(
        "SELECT COUNT(*) FROM order_status_log WHERE order_id=%s AND remark LIKE '%%自动取消%%'",
        (order["id"],),
    )
    assert logs[0] == 1

async def test_order_requires_address(client):
    _, _seller, _, buyer, item = await _setup_pair(client)

    resp = await client.post(
        "/api/v1/orders",
        headers={**buyer, "Idempotency-Key": str(uuid.uuid4())},
        json={"item_id": item["id"]},
    )
    assert resp.status_code == 422


async def test_order_rejects_others_address(client):
    _, _seller, _, buyer, item = await _setup_pair(client)
    _, other = await register(client, "other02")
    address = await create_address(client, other)

    resp = await client.post(
        "/api/v1/orders",
        headers={**buyer, "Idempotency-Key": str(uuid.uuid4())},
        json={"item_id": item["id"], "address_id": address["id"]},
    )
    assert resp.status_code == 404


async def test_order_snapshot_survives_address_deletion(client):
    _, _seller, _, buyer, item = await _setup_pair(client)
    address = await create_address(client, buyer, receiver="张三")
    order = (
        await create_order(client, buyer, item["id"], address_id=address["id"])
    ).json()["data"]

    # 删掉地址
    assert (await client.delete(f"/api/v1/addresses/{address['id']}", headers=buyer)).status_code == 200

    # 订单里的快照还在
    detail = await client.get(f"/api/v1/orders/{order['id']}", headers=buyer)
    assert detail.status_code == 200
    snapshot = detail.json()["data"]["address_snapshot"]
    assert snapshot["receiver"] == "张三"
    assert snapshot["detail"] == "科技园路 1 号 101 室"


async def test_seller_cancel_unpaid_order(client):
    seller_user, seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]

    resp = await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=seller, json={})
    assert resp.status_code == 200
    assert resp.json()["data"]["refunded"] is False
    assert db_one("SELECT status FROM orders WHERE id=%s", (order["id"],))[0] == "cancelled"
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "on_sale"
    log = db_one(
        "SELECT operator_id, remark FROM order_status_log WHERE order_id=%s ORDER BY id DESC LIMIT 1",
        (order["id"],),
    )
    assert log[0] == seller_user["id"]
    assert log[1] == "卖家取消"


async def test_seller_cancel_paid_order_refunds_buyer(client):
    seller_user, seller, buyer_user, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]
    await recharge(client, buyer, "150.00")
    await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)

    resp = await client.post(
        f"/api/v1/orders/{order['id']}/cancel", headers=seller, json={"reason": "商品有问题"}
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["refunded"] is True
    assert resp.json()["data"]["balance"] == "150.00"

    # 钱退给买家，卖家余额没有变化
    assert str(db_one("SELECT balance FROM wallet WHERE user_id=%s", (buyer_user["id"],))[0]) == "150.00"
    assert str(db_one("SELECT balance FROM wallet WHERE user_id=%s", (seller_user["id"],))[0]) == "0.00"
    assert db_one("SELECT status FROM payment WHERE order_id=%s", (order["id"],))[0] == "refunded"
    assert db_one("SELECT status FROM item WHERE id=%s", (item["id"],))[0] == "on_sale"


async def test_seller_cannot_cancel_shipped_order(client):
    _, seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]
    await recharge(client, buyer, "150.00")
    await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)
    await client.post(f"/api/v1/orders/{order['id']}/ship", headers=seller)

    resp = await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=seller, json={})
    assert resp.status_code == 409


async def test_ship_with_tracking_no(client):
    _, seller, _, buyer, item = await _setup_pair(client)
    order = (await create_order(client, buyer, item["id"])).json()["data"]
    await recharge(client, buyer, "150.00")
    await client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer)

    resp = await client.post(
        f"/api/v1/orders/{order['id']}/ship",
        headers=seller,
        json={"tracking_no": "SF1234567890"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["tracking_no"] == "SF1234567890"

    detail = await client.get(f"/api/v1/orders/{order['id']}", headers=buyer)
    assert detail.json()["data"]["tracking_no"] == "SF1234567890"
    # 订单列表也带上物流单号
    listed = await client.get("/api/v1/orders", headers=buyer)
    assert listed.json()["data"]["items"][0]["tracking_no"] == "SF1234567890"
