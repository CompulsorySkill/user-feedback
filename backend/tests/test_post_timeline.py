"""反馈时间线与任务接受 / 完成。"""

from __future__ import annotations

import time
from datetime import datetime

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import insert_board, insert_post, insert_user

BASE = datetime(2026, 5, 1, 12, 0, 0)
SSO_SECRET = "test-sso-secret-0123456789abcdef012345"
TEST_SESSION_SECRET = "test-session-secret-0123456789abcdef012345"
ADMIN_EMAIL = "admin@example.com"


@pytest.fixture(autouse=True)
def sso_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "sso_secrets", [SSO_SECRET])
    monkeypatch.setattr(settings, "session_jwt_secret", TEST_SESSION_SECRET)
    monkeypatch.setattr(
        settings,
        "admin_emails",
        "admin@example.com,worker@example.com,peer@example.com",
    )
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


def mention_doc(*user_ids: int) -> dict:
    nodes = []
    for user_id in user_ids:
        nodes.append(
            {"type": "mention", "attrs": {"id": str(user_id), "label": f"U{user_id}"}}
        )
        nodes.append({"type": "text", "text": " "})
    return {
        "type": "doc",
        "content": [{"type": "paragraph", "content": nodes}],
    }


async def test_create_post_records_creation_event(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn, slug="general", name="General")
    await login(client, "worker@example.com", name="Worker")

    response = await client.post(
        "/api/v1/boards/general/posts",
        json={
            "title": "时间线起点",
            "content": {"type": "doc", "content": [{"type": "paragraph"}]},
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text
    timeline = response.json()["timeline"]
    assert len(timeline) == 1
    assert timeline[0]["event_type"] == "created"
    assert timeline[0]["to_status"] is None
    assert timeline[0]["actor_name"] == "Worker"


async def test_category_change_records_actor(client: AsyncClient, sqlite_conn) -> None:
    """时间线承载分类值（NULL = 未分类），事件类型为 category_changed。"""
    admin_id = insert_user(sqlite_conn, email=ADMIN_EMAIL, display_name="Admin")
    board_id = insert_board(sqlite_conn)
    post_id = insert_post(
        sqlite_conn,
        board_id=board_id,
        title="分类流转",
        created_at=BASE,
        author_id=admin_id,
    )

    await login(client, ADMIN_EMAIL, name="Admin")
    response = await client.patch(
        f"/api/v1/posts/{post_id}/category", json={"category": "planned"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["category"] == "planned"
    assert body["status"] == "open"
    event = body["timeline"][-1]
    assert event["event_type"] == "category_changed"
    assert event["from_status"] is None
    assert event["to_status"] == "planned"
    assert event["actor_name"] == "Admin"
