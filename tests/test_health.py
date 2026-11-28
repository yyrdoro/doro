async def test_healthz_checks_database(client):
    resp = await client.get("/api/v1/healthz")
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "healthy"
    # 中间件应该给每个响应打上 request id
    assert resp.headers.get("x-request-id")


async def test_unknown_path_uses_unified_envelope(client):
    resp = await client.get("/api/v1/nope")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == 40400
    assert body["data"] is None
