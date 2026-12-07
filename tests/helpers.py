"""测试用的快捷构造器和数据库直连工具。"""

import os
import uuid
from urllib.parse import urlparse

import pymysql

DEFAULT_PASSWORD = "Passw0rd!"

# conftest.py 会在导入本模块前设置好 TEST_DATABASE_URL（来源是 .env 或环境变量）
_raw_url = os.environ.get("TEST_DATABASE_URL")
if not _raw_url:
    raise RuntimeError("TEST_DATABASE_URL 未设置：请通过 pytest 运行（conftest 会注入）")
_url = urlparse(_raw_url)
DB_KW = {
    "host": _url.hostname or "127.0.0.1",
    "port": _url.port or 3306,
    "user": _url.username or "root",
    "password": _url.password or "",
    "database": (_url.path or "/secondhand_test").lstrip("/"),
}


def _connect():
    # 与 app/db/session.py 保持一致：会话时区设为 UTC，否则 NOW() 返回的是本地时间
    return pymysql.connect(
        **DB_KW, charset="utf8mb4", autocommit=True,
        init_command="SET time_zone = '+00:00'",
    )


def db_exec(sql: str, params=()):
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.rowcount
    finally:
        conn.close()


def db_one(sql: str, params=()):
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()
    finally:
        conn.close()


async def register(client, username: str, password: str = DEFAULT_PASSWORD):
    resp = await client.post("/api/v1/auth/register", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    return data["user"], {"Authorization": f"Bearer {data['tokens']['access_token']}"}


async def create_item(client, headers, *, title="测试商品", price="10.00", category_id=1):
    resp = await client.post(
        "/api/v1/items", headers=headers,
        json={"title": title, "price": price, "category_id": category_id},
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["data"]


async def create_address(client, headers, receiver="测试收货人"):
    resp = await client.post(
        "/api/v1/addresses",
        headers=headers,
        json={
            "receiver": receiver,
            "phone": "13800138000",
            "province": "广东省",
            "city": "深圳市",
            "district": "南山区",
            "detail": "科技园路 1 号 101 室",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


async def create_order(
    client, headers, item_id: int, key: str | None = None, address_id: int | None = None
):
    # 下单必须带地址；没传就临时建一个（每个用例会清理数据，不会撞 5 个上限）
    if address_id is None:
        address_id = (await create_address(client, headers))["id"]
    resp = await client.post(
        "/api/v1/orders",
        headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={"item_id": item_id, "address_id": address_id},
    )
    return resp


async def recharge(client, headers, amount="100.00"):
    resp = await client.post(
        "/api/v1/wallet/recharge",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"amount": amount},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]
