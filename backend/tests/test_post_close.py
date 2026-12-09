"""作者的「不再需要了」与管理员的重开：与 category 是两件独立的事。"""

from __future__ import annotations

import time
from datetime import datetime

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import TEST_SSO_SECRET, insert_board, insert_post, insert_user

ADMIN_EMAIL = "admin@example.com"
AUTHOR_EMAIL = "alice@example.com"
BASE = datetime(2026, 4, 1, 12, 0, 0)


def sso_token(email: str) -> str:
    payload = {"email": email, "exp": int(time.time()) + 300}
    return jwt.encode(payload, TEST_SSO_SECRET, algorithm="HS256")


async def login(client: AsyncClient, email: str) -> None:
    response = await client.get(
        "/api/sso/jwt",
        params={"token": sso_token(email), "return_to": "/"},
        follow_redirects=False,
    )
    assert response.status_code in {302, 303}


@pytest.fixture(autouse=True)
def _disable_rate_limit() -> None:
    settings.rate_limit_enabled = False


async def _author_post(client: AsyncClient, sqlite_conn, **kwargs) -> tuple[int, str]:
    author_id = insert_user(sqlite_conn, email=AUTHOR_EMAIL, display_name="Alice")
    board = insert_board(sqlite_conn)
    post_id = insert_post(
        sqlite_conn,
        board_id=board,
        title="我的反馈",
        created_at=BASE,
        author_id=author_id,
        **kwargs,
    )
    await login(client, AUTHOR_EMAIL)
    return author_id, post_id


async def test_author_closes_own_post_once(client: AsyncClient, sqlite_conn) -> None:
    _, post_id = await _author_post(client, sqlite_conn)

    closed = await client.post(f"/api/v1/posts/{post_id}/close")
    assert closed.status_code == 200, closed.text
    body = closed.json()
    assert body["status"] == "closed"
    assert body["closed_at"] is not None
    assert body["can_close"] is False
    assert body["can_edit"] is False
    assert body["can_reopen"] is False
    assert body["timeline"][-1]["event_type"] == "closed_by_author"

    again = await client.post(f"/api/v1/posts/{post_id}/close")
    assert again.status_code == 409
    assert again.json()["code"] == "POST_ALREADY_CLOSED"


async def test_close_requires_login_and_authorship(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=AUTHOR_EMAIL)
    other_id = insert_user(sqlite_conn, email="bob@example.com")
    board = insert_board(sqlite_conn)
    post_id = insert_post(
        sqlite_conn,
        board_id=board,
        title="别人的反馈",
        created_at=BASE,
        author_id=other_id,
    )

    anonymous = await client.post(f"/api/v1/posts/{post_id}/close")
    assert anonymous.status_code == 403
    assert anonymous.json()["code"] == "IDENTITY_REQUIRED"

    await login(client, AUTHOR_EMAIL)
    stranger = await client.post(f"/api/v1/posts/{post_id}/close")
    assert stranger.status_code == 403
    assert stranger.json()["code"] == "CLOSE_FORBIDDEN"


async def test_admin_reopen_clears_author_close(
    client: AsyncClient, sqlite_conn
) -> None:
    _, post_id = await _author_post(client, sqlite_conn)
    await client.post(f"/api/v1/posts/{post_id}/close")

    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)

    reopened = await client.post(f"/api/v1/posts/{post_id}/reopen")
    assert reopened.status_code == 200, reopened.text
    body = reopened.json()
    assert body["status"] == "open"
    assert body["closed_at"] is None
    assert body["can_reopen"] is False
    assert body["timeline"][-1]["event_type"] == "reopened"


async def test_reopen_is_idempotent(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="没关过", created_at=BASE)
    await login(client, ADMIN_EMAIL)

    response = await client.post(f"/api/v1/posts/{post_id}/reopen")
    assert response.status_code == 200
    assert response.json()["status"] == "open"


async def test_reopen_keeps_terminal_category_closed(
    client: AsyncClient, sqlite_conn
) -> None:
    """重开只撤销作者关闭；分类仍是终态时 status 保持 closed。"""
    _, post_id = await _author_post(client, sqlite_conn)
    await client.post(f"/api/v1/posts/{post_id}/close")

    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    await client.patch(
        f"/api/v1/posts/{post_id}/category", json={"category": "not_planned"}
    )
    reopened = await client.post(f"/api/v1/posts/{post_id}/reopen")

    body = reopened.json()
    assert body["closed_at"] is None
    assert body["category"] == "not_planned"
    assert body["status"] == "closed"


async def test_reopen_requires_admin(client: AsyncClient, sqlite_conn) -> None:
    _, post_id = await _author_post(client, sqlite_conn)
    await client.post(f"/api/v1/posts/{post_id}/close")

    response = await client.post(f"/api/v1/posts/{post_id}/reopen")
    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


async def test_author_closed_post_still_allows_admin_edit(
    client: AsyncClient, sqlite_conn
) -> None:
    _, post_id = await _author_post(client, sqlite_conn)
    await client.post(f"/api/v1/posts/{post_id}/close")

    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    edited = await client.patch(
        f"/api/v1/posts/{post_id}", json={"title": "管理员改已关闭帖"}
    )
    assert edited.status_code == 200
    assert edited.json()["title"] == "管理员改已关闭帖"
