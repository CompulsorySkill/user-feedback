"""角色调整：只有系统管理员能提升 / 降级管理员，且系统管理员本身不可被界面改动。"""

from __future__ import annotations

import json
import time

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import insert_user

SSO_SECRET = "test-sso-secret-0123456789abcdef012345"
TEST_SESSION_SECRET = "test-session-secret-0123456789abcdef012345"
SYSTEM_ADMIN = "boss@example.com"
PROMOTED = "promote@example.com"
DEMOTED = "demote@example.com"
PLAIN_ADMIN = "admin@example.com"


@pytest.fixture(autouse=True)
def role_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "sso_secrets", [SSO_SECRET])
    monkeypatch.setattr(settings, "session_jwt_secret", TEST_SESSION_SECRET)
    monkeypatch.setattr(settings, "admin_emails", SYSTEM_ADMIN)
    monkeypatch.setattr(settings, "sso_return_to_default", "/")


def sso_token(email: str) -> str:
    payload = {"email": email, "exp": int(time.time()) + 300}
    return jwt.encode(payload, SSO_SECRET, algorithm="HS256")


async def login(client: AsyncClient, email: str) -> None:
    response = await client.get(
        "/api/sso/jwt",
        params={"token": sso_token(email), "return_to": "/"},
        follow_redirects=False,
    )
    assert response.status_code in {302, 303}, response.text


async def logout(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/logout")


def audit_rows(conn) -> list[tuple]:
    return conn.execute(
        "SELECT action, actor_email, target_type, target_id, detail"
        " FROM audit_logs ORDER BY id"
    ).fetchall()


async def test_system_admin_promotes_user(client: AsyncClient, sqlite_conn) -> None:
    user_id = insert_user(sqlite_conn, email=PROMOTED)
    await login(client, SYSTEM_ADMIN)

    response = await client.patch(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "admin"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["role"] == "admin"
    assert body["is_system_admin"] is False
    assert body["email"] == PROMOTED

    # 目标下一次请求即获得管理员能力。
    await logout(client)
    await login(client, PROMOTED)
    me = (await client.get("/api/v1/auth/me")).json()
    assert me["user"]["role"] == "admin"
    assert (await client.get("/api/v1/admin/users")).status_code == 200


async def test_system_admin_demotes_admin(client: AsyncClient, sqlite_conn) -> None:
    user_id = insert_user(sqlite_conn, email=DEMOTED, role="admin")
    await login(client, SYSTEM_ADMIN)

    response = await client.patch(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "user"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "user"

    await logout(client)
    await login(client, DEMOTED)
    response = await client.get("/api/v1/admin/users")
    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


async def test_plain_admin_cannot_change_roles(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=PLAIN_ADMIN, role="admin")
    target_id = insert_user(sqlite_conn, email=PROMOTED)
    await login(client, PLAIN_ADMIN)

    response = await client.patch(
        f"/api/v1/admin/users/{target_id}/role", json={"role": "admin"}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "SYSTEM_ADMIN_REQUIRED"

    row = sqlite_conn.execute(
        "SELECT role FROM users WHERE id=?", (target_id,)
    ).fetchone()
    assert row == ("user",)


async def test_anonymous_cannot_change_roles(client: AsyncClient, sqlite_conn) -> None:
    user_id = insert_user(sqlite_conn, email=PROMOTED)

    response = await client.patch(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "admin"}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


async def test_system_admin_target_is_rejected(
    client: AsyncClient, sqlite_conn
) -> None:
    """系统管理员只能由 ADMIN_EMAILS 决定：界面改不了，哪怕请求降级。"""
    system_admin_id = insert_user(sqlite_conn, email=SYSTEM_ADMIN)
    await login(client, SYSTEM_ADMIN)

    for role in ("user", "admin"):
        response = await client.patch(
            f"/api/v1/admin/users/{system_admin_id}/role", json={"role": role}
        )
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "CANNOT_CHANGE_SYSTEM_ADMIN"

    row = sqlite_conn.execute(
        "SELECT role FROM users WHERE id=?", (system_admin_id,)
    ).fetchone()
    assert row == ("user",)


async def test_unknown_user_returns_404(client: AsyncClient) -> None:
    await login(client, SYSTEM_ADMIN)

    response = await client.patch(
        "/api/v1/admin/users/9999/role", json={"role": "admin"}
    )
    assert response.status_code == 404
    assert response.json()["code"] == "USER_NOT_FOUND"


async def test_repeated_request_is_idempotent_and_audited(
    client: AsyncClient, sqlite_conn
) -> None:
    user_id = insert_user(sqlite_conn, email=PROMOTED)
    await login(client, SYSTEM_ADMIN)

    first = await client.patch(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "admin"}
    )
    second = await client.patch(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "admin"}
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["role"] == "admin"

    rows = audit_rows(sqlite_conn)
    assert len(rows) == 2
    action, actor_email, target_type, target_id, raw = rows[0]
    assert action == "user.role_change"
    assert actor_email == SYSTEM_ADMIN
    assert target_type == "user"
    assert target_id == str(user_id)
    detail = json.loads(raw)
    assert detail["from"] == "user"
    assert detail["to"] == "admin"
    assert detail["noop"] is False
    assert json.loads(rows[1][4])["noop"] is True


async def test_role_change_validates_payload(client: AsyncClient, sqlite_conn) -> None:
    user_id = insert_user(sqlite_conn, email=PROMOTED)
    await login(client, SYSTEM_ADMIN)

    # 不能把用户直接写成 system_admin：它只能由 ADMIN_EMAILS 派生。
    response = await client.patch(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "system_admin"}
    )
    assert response.status_code == 422

    row = sqlite_conn.execute(
        "SELECT role FROM users WHERE id=?", (user_id,)
    ).fetchone()
    assert row == ("user",)
