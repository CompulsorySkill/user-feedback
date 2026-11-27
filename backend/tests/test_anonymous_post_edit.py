"""匿名作者编辑自己的反馈，以及编辑事件进入时间线。"""

from __future__ import annotations

import time

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import TEST_SSO_SECRET, insert_board, insert_user

SSO_SECRET = TEST_SSO_SECRET
ADMIN_EMAIL = "admin@example.com"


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


async def anonymous_post(
    client: AsyncClient, *, title: str = "匿名反馈", name: str | None = None
) -> dict:
    payload = {"title": title, "content": doc("原正文")}
    if name is not None:
        payload["anonymous_name"] = name
    created = await client.post("/api/v1/boards/product/posts", json=payload)
    assert created.status_code == 201, created.text
    return created.json()


# --------------------------------------------------------------------------- #
# 匿名作者编辑
# --------------------------------------------------------------------------- #


async def test_anonymous_author_can_edit_own_post(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client, name="路人甲")
    assert created["is_anonymous"] is True
    assert created["can_edit"] is True
    assert created["can_close"] is False

    response = await client.patch(
        f"/api/v1/posts/{created['id']}",
        json={"title": "改过的标题", "content": doc("改过的正文")},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "改过的标题"
    assert body["excerpt"] == "改过的正文"
    assert body["can_edit"] is True
    assert [event["event_type"] for event in body["timeline"]] == ["created", "edited"]
    edited = body["timeline"][-1]
    assert edited["actor_name"] == "路人甲"
    assert edited["from_status"] is None
    assert edited["to_status"] is None


async def test_edit_event_falls_back_to_anonymous_label(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "没有昵称也记一条"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["timeline"][-1]["actor_name"] == "匿名用户"


async def test_other_anonymous_visitor_cannot_edit(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)

    # 换一个访客：清掉手里的 cookie，再发一条以拿到另一枚匿名身份。
    client.cookies.clear()
    await anonymous_post(client, title="别人的反馈")

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "劫持标题"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "POST_EDIT_FORBIDDEN"


async def test_visitor_without_cookie_cannot_edit(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)
    client.cookies.clear()

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "无凭据修改"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "POST_EDIT_FORBIDDEN"


async def test_logged_in_stranger_cannot_edit_anonymous_post(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)
    client.cookies.clear()
    insert_user(sqlite_conn, email="bob@example.com")
    await login(client, "bob@example.com")

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "路人修改"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "POST_EDIT_FORBIDDEN"


async def test_anonymous_author_cannot_edit_closed_post(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)
    sqlite_conn.execute(
        "UPDATE posts SET status = 'closed' WHERE id = ?",
        (created["id"].replace("-", ""),),
    )
    sqlite_conn.commit()

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "关闭后修改"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "POST_CLOSED"


async def test_anonymous_author_cannot_move_board(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    insert_board(sqlite_conn, slug="other", name="其他板块")
    created = await anonymous_post(client)

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"board_slug": "other"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "POST_BOARD_MOVE_FORBIDDEN"


async def test_edit_without_changes_records_no_event(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client, name="路人甲")

    response = await client.patch(
        f"/api/v1/posts/{created['id']}",
        json={"title": created["title"], "content": created["content"]},
    )

    assert response.status_code == 200, response.text
    assert [event["event_type"] for event in response.json()["timeline"]] == ["created"]


async def test_anonymous_author_keeps_edit_right_after_posting_locked(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)
    sqlite_conn.execute(
        "UPDATE boards SET permissions = ?",
        ('{"post": "user", "vote": "anonymous", "comment": "anonymous"}',),
    )
    sqlite_conn.commit()

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "关掉游客发布后仍可改"}
    )

    assert response.status_code == 200, response.text


async def test_anonymous_edit_is_rate_limited(client: AsyncClient, sqlite_conn) -> None:
    insert_board(sqlite_conn)
    created = await anonymous_post(client)

    for index in range(20):
        response = await client.patch(
            f"/api/v1/posts/{created['id']}", json={"title": f"第 {index} 次修改"}
        )
        assert response.status_code == 200, response.text

    blocked = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"title": "第二十一次"}
    )

    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"


# --------------------------------------------------------------------------- #
# 登录作者 / 管理员
# --------------------------------------------------------------------------- #


async def test_logged_in_author_flags_and_admin_edit_event(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    insert_user(sqlite_conn, email="alice@example.com", display_name="Alice")
    await login(client, "alice@example.com")
    created = await client.post(
        "/api/v1/boards/product/posts",
        json={"title": "登录作者的反馈", "content": doc()},
    )
    post_id = created.json()["id"]
    assert created.json()["can_edit"] is True
    assert created.json()["can_close"] is True

    client.cookies.clear()
    await login(client, ADMIN_EMAIL, name="Admin")
    response = await client.patch(
        f"/api/v1/posts/{post_id}", json={"title": "管理员改标题"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert [event["event_type"] for event in body["timeline"]] == ["created", "edited"]
    assert body["timeline"][-1]["actor_name"] == "Admin"
    assert body["can_edit"] is True
    # 管理员不是作者，作者专有的关闭入口不开。
    assert body["can_close"] is False


async def test_admin_can_move_board_and_records_edit_event(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    insert_board(sqlite_conn, slug="other", name="其他板块")
    created = await anonymous_post(client)
    client.cookies.clear()
    await login(client, ADMIN_EMAIL, name="Admin")

    response = await client.patch(
        f"/api/v1/posts/{created['id']}", json={"board_slug": "other"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["board"]["slug"] == "other"
    assert response.json()["timeline"][-1]["event_type"] == "edited"


async def test_closed_post_has_no_close_flag(client: AsyncClient, sqlite_conn) -> None:
    insert_board(sqlite_conn)
    insert_user(sqlite_conn, email="alice@example.com", display_name="Alice")
    await login(client, "alice@example.com")
    created = await client.post(
        "/api/v1/boards/product/posts",
        json={"title": "要被关掉的反馈", "content": doc()},
    )
    post_id = created.json()["id"]
    closed = await client.patch(
        f"/api/v1/posts/{post_id}/status", json={"status": "closed"}
    )
    assert closed.status_code == 200, closed.text

    body = closed.json()
    assert body["can_close"] is False
    assert body["can_edit"] is False
