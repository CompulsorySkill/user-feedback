"""发布 / 编辑反馈时填写的联系方式：只对作者本人与管理员可见。"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app
from tests.conftest import TEST_SSO_SECRET, insert_board

SSO_SECRET = TEST_SSO_SECRET
ADMIN_EMAIL = "admin@example.com"
CONTACT = "办公电话 010-1234 5678，联系人：张三"


def doc(text: str = "正文") -> dict:
    return {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


@pytest.fixture(autouse=True)
def dev_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "admin_emails", ADMIN_EMAIL)
    monkeypatch.setattr(settings, "sso_return_to_default", "/")


def sso_token(email: str, *, name: str | None = None) -> str:
    payload = {"email": email, "exp": int(time.time()) + 300}
    if name:
        payload["name"] = name
    return jwt.encode(payload, SSO_SECRET, algorithm="HS256")


async def login(client: AsyncClient, email: str, *, name: str | None = None) -> None:
    response = await client.get(
        "/api/sso/jwt",
        params={"token": sso_token(email, name=name), "return_to": "/"},
        follow_redirects=False,
    )
    assert response.status_code == 302, response.text


@asynccontextmanager
async def other_visitor() -> AsyncIterator[AsyncClient]:
    """另一份 cookie 罐的访客：用来证明联系方式不对旁入可见。"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def create_post(client: AsyncClient, **extra) -> dict:
    payload = {"title": "带联系方式的反馈", "content": doc(), **extra}
    response = await client.post("/api/v1/boards/product/posts", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# 发布
# --------------------------------------------------------------------------- #


async def test_anonymous_author_sees_own_contact(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)

    created = await create_post(client, contact=CONTACT)

    assert created["contact"] == CONTACT
    detail = await client.get(f"/api/v1/posts/{created['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["contact"] == CONTACT


async def test_contact_blank_is_stored_as_null(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)

    created = await create_post(client, contact="   ")

    assert created["contact"] is None
    row = sqlite_conn.execute(
        "SELECT contact FROM posts WHERE id = ?", (uuid.UUID(created["id"]).hex,)
    ).fetchone()
    assert row == (None,)


async def test_contact_over_length_is_rejected(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)

    response = await client.post(
        "/api/v1/boards/product/posts",
        json={"title": "太长", "content": doc(), "contact": "x" * 201},
    )

    assert response.status_code == 422, response.text


# --------------------------------------------------------------------------- #
# 可见范围
# --------------------------------------------------------------------------- #


async def test_contact_hidden_from_strangers(client: AsyncClient, sqlite_conn) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    async with other_visitor() as stranger:
        detail = await stranger.get(f"/api/v1/posts/{created['id']}")

    assert detail.status_code == 200, detail.text
    assert detail.json()["contact"] is None
    assert CONTACT not in detail.text


async def test_contact_hidden_from_other_logged_in_user(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    async with other_visitor() as other:
        await login(other, "bob@example.com", name="Bob")
        detail = await other.get(f"/api/v1/posts/{created['id']}")

    assert detail.status_code == 200, detail.text
    assert detail.json()["contact"] is None
    assert CONTACT not in detail.text


async def test_admin_sees_contact(client: AsyncClient, sqlite_conn) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    async with other_visitor() as admin:
        await login(admin, ADMIN_EMAIL, name="管理员")
        detail = await admin.get(f"/api/v1/posts/{created['id']}")

    assert detail.status_code == 200, detail.text
    # 反馈仍属于第一个客户端的匿名身份，管理员靠角色拿到联系方式。
    assert detail.json()["is_anonymous"] is True
    assert detail.json()["contact"] == CONTACT


async def test_list_endpoints_never_return_contact(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    await create_post(client, contact=CONTACT)

    response = await client.get("/api/v1/posts")

    assert response.status_code == 200, response.text
    assert "contact" not in response.text


# --------------------------------------------------------------------------- #
# 编辑
# --------------------------------------------------------------------------- #


async def test_author_can_update_contact(client: AsyncClient, sqlite_conn) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"contact": "改成 13900000000"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["contact"] == "改成 13900000000"
    assert body["title"] == created["title"]
    # 联系方式变化也算一次编辑，时间线留痕（事件本身不带字段明细）。
    assert [event["event_type"] for event in body["timeline"]] == ["created", "edited"]


async def test_author_can_clear_contact(client: AsyncClient, sqlite_conn) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"contact": "  "}
    )

    assert response.status_code == 200, response.text
    assert response.json()["contact"] is None


async def test_unchanged_contact_does_not_add_timeline_event(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"contact": CONTACT}
    )

    assert response.status_code == 200, response.text
    assert [event["event_type"] for event in response.json()["timeline"]] == ["created"]


async def test_admin_update_audits_contact_change(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await create_post(client, contact=CONTACT)

    async with other_visitor() as admin:
        await login(admin, ADMIN_EMAIL, name="管理员")
        response = await admin.patch(
            f"/api/v1/posts/{created['id']}", json={"contact": "换成李四 13800000000"}
        )

    assert response.status_code == 200, response.text
    assert response.json()["contact"] == "换成李四 13800000000"

    row = sqlite_conn.execute(
        "SELECT detail FROM audit_logs WHERE action = 'post.update'"
        " ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row is not None
    assert '"contact_changed": true' in row[0]
    # 只记布尔，不把联系方式明文写进审计日志。
    assert "13800000000" not in row[0]
