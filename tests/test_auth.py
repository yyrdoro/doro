import pytest
from helpers import DEFAULT_PASSWORD, register


async def test_register_returns_user_and_tokens(client):
    user, _ = await register(client, "alice001")
    assert user["username"] == "alice001"
    assert user["status"] == "active"
    assert user["created_at"]


async def test_register_duplicate_username_conflicts(client):
    await register(client, "alice001")
    resp = await client.post(
        "/api/v1/auth/register", json={"username": "alice001", "password": DEFAULT_PASSWORD}
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == 40900


@pytest.mark.parametrize("pwd", ["short1!", "密码密码密码", "Abc 1234", "A1!" * 10])
async def test_register_rejects_bad_password(client, pwd):
    resp = await client.post("/api/v1/auth/register", json={"username": "bob001", "password": pwd})
    assert resp.status_code == 422
    assert resp.json()["code"] == 42200


async def test_login_success_and_wrong_password(client):
    await register(client, "alice001")
    ok = await client.post(
        "/api/v1/auth/login", json={"username": "alice001", "password": DEFAULT_PASSWORD}
    )
    assert ok.status_code == 200

    bad = await client.post(
        "/api/v1/auth/login", json={"username": "alice001", "password": "WrongPass1!"}
    )
    assert bad.status_code == 401
    assert bad.json()["message"] == "用户名或密码错误"


async def test_me_requires_token(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["message"] == "缺少访问令牌"


async def test_me_returns_current_user(client):
    _, headers = await register(client, "alice001")
    resp = await client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["username"] == "alice001"


async def test_refresh_rotates_and_old_token_dies(client):
    resp = await client.post(
        "/api/v1/auth/register", json={"username": "alice001", "password": DEFAULT_PASSWORD}
    )
    tokens = resp.json()["data"]["tokens"]

    first = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert first.status_code == 200
    new_refresh = first.json()["data"]["refresh_token"]
    assert new_refresh != tokens["refresh_token"]

    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401


async def test_change_password_revokes_refresh_tokens(client):
    _, headers = await register(client, "alice001")
    login = await client.post(
        "/api/v1/auth/login", json={"username": "alice001", "password": DEFAULT_PASSWORD}
    )
    refresh = login.json()["data"]["tokens"]["refresh_token"]

    resp = await client.put(
        "/api/v1/users/me/password", headers=headers,
        json={"old_password": DEFAULT_PASSWORD, "new_password": "NewPassw0rd!"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["revoked_tokens"] >= 1

    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert replay.status_code == 401

    old = await client.post(
        "/api/v1/auth/login", json={"username": "alice001", "password": DEFAULT_PASSWORD}
    )
    assert old.status_code == 401
    new = await client.post(
        "/api/v1/auth/login", json={"username": "alice001", "password": "NewPassw0rd!"}
    )
    assert new.status_code == 200


async def test_update_profile_whitelists_fields(client):
    _, headers = await register(client, "alice001")
    resp = await client.put(
        "/api/v1/users/me", headers=headers,
        json={"nickname": "小明", "bio": "简介", "username": "hacker", "phone": "13800000000"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["nickname"] == "小明"
    assert data["username"] == "alice001"   # 白名单：改不了
    assert data["phone"] is None
