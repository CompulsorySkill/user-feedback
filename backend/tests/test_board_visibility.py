"""看板可见性：看不见就是不存在（404），且不出现在任何列表、计数或引用里。"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import TEST_SSO_SECRET, insert_board, insert_post

ADMIN_EMAIL = "admin@example.com"
USER_EMAIL = "alice@example.com"
NOW = datetime.now(UTC)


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
    monkeypatch.setattr(settings, "rate_limit_enabled", False)


def sso_token(email: str) -> str:
    return jwt.encode(
        {"email": email, "exp": int(time.time()) + 300},
        TEST_SSO_SECRET,
        algorithm="HS256",
    )


async def login(client: AsyncClient, email: str) -> None:
    response = await client.get(
        "/api/sso/jwt",
        params={"token": sso_token(email), "return_to": "/"},
        follow_redirects=False,
    )
    assert response.status_code == 302, response.text


@pytest.fixture
def boards(sqlite_conn) -> dict[str, int]:
    """三块看板：公开 / 仅登录可看 / 仅管理员可看，各有反馈。"""
    ids = {
        "public": insert_board(sqlite_conn, slug="public", name="公开看板"),
        "login": insert_board(
            sqlite_conn,
            slug="login",
            name="登录可见",
            permissions={"view": "user", "act": "user"},
        ),
        "secret": insert_board(
            sqlite_conn,
            slug="secret",
            name="管理员可见",
            permissions={"view": "admin", "act": "admin"},
        ),
    }
    for slug, board_id in ids.items():
        insert_post(
            sqlite_conn,
            board_id=board_id,
            title=f"{slug} 的反馈",
            created_at=NOW - timedelta(minutes=1),
            anonymous_name=f"{slug}-作者",
        )
    return ids


async def test_board_list_only_contains_viewable_boards(
    client: AsyncClient, boards: dict[str, int]
) -> None:
    anonymous = (await client.get("/api/v1/boards")).json()
    assert [item["slug"] for item in anonymous] == ["public"]

    await login(client, USER_EMAIL)
    as_user = (await client.get("/api/v1/boards")).json()
    assert [item["slug"] for item in as_user] == ["public", "login"]

    await login(client, ADMIN_EMAIL)
    as_admin = (await client.get("/api/v1/boards")).json()
    assert [item["slug"] for item in as_admin] == ["public", "login", "secret"]


@pytest.mark.parametrize("slug", ["login", "secret"])
async def test_hidden_board_is_404(
    client: AsyncClient, boards: dict[str, int], slug: str
) -> None:
    detail = await client.get(f"/api/v1/boards/{slug}")
    assert detail.status_code == 404
    assert detail.json()["code"] == "BOARD_NOT_FOUND"

    posts = await client.get(f"/api/v1/boards/{slug}/posts")
    assert posts.status_code == 404
    assert posts.json()["code"] == "BOARD_NOT_FOUND"


async def test_aggregate_feed_and_search_skip_hidden_boards(
    client: AsyncClient, boards: dict[str, int]
) -> None:
    feed = (await client.get("/api/v1/posts")).json()["items"]
    assert [item["board_slug"] for item in feed] == ["public"]

    search = (await client.get("/api/v1/posts", params={"q": "的反馈"})).json()["items"]
    assert [item["board_slug"] for item in search] == ["public"]

    await login(client, USER_EMAIL)
    as_user = (await client.get("/api/v1/posts")).json()["items"]
    assert sorted(item["board_slug"] for item in as_user) == ["login", "public"]

    await login(client, ADMIN_EMAIL)
    as_admin = (await client.get("/api/v1/posts")).json()["items"]
    assert sorted(item["board_slug"] for item in as_admin) == [
        "login",
        "public",
        "secret",
    ]


async def test_aggregate_feed_pagination_stays_correct(
    client: AsyncClient, sqlite_conn
) -> None:
    public = insert_board(sqlite_conn, slug="public", name="公开看板")
    secret = insert_board(
        sqlite_conn,
        slug="secret",
        name="管理员可见",
        permissions={"view": "admin", "act": "admin"},
    )
    for index in range(6):
        insert_post(
            sqlite_conn,
            board_id=public,
            title=f"公开 {index}",
            created_at=NOW - timedelta(minutes=index),
        )
        insert_post(
            sqlite_conn,
            board_id=secret,
            title=f"隐藏 {index}",
            created_at=NOW - timedelta(minutes=index, seconds=30),
        )

    first = (await client.get("/api/v1/posts", params={"limit": 2})).json()
    assert [item["title"] for item in first["items"]] == ["公开 0", "公开 1"]
    cursor = first["next_cursor"]
    assert cursor is not None

    second = (
        await client.get("/api/v1/posts", params={"limit": 2, "cursor": cursor})
    ).json()
    assert [item["title"] for item in second["items"]] == ["公开 2", "公开 3"]


async def test_post_detail_and_comments_of_hidden_board_are_404(
    client: AsyncClient, sqlite_conn
) -> None:
    secret = insert_board(
        sqlite_conn,
        slug="secret",
        name="管理员可见",
        permissions={"view": "admin", "act": "admin"},
    )
    post_id = insert_post(
        sqlite_conn, board_id=secret, title="秘密反馈", created_at=NOW
    )

    for path in (f"/api/v1/posts/{post_id}", f"/api/v1/posts/{post_id}/comments"):
        response = await client.get(path)
        assert response.status_code == 404, path
        assert response.json()["code"] == "POST_NOT_FOUND"

    # 看不见就不允许参与：投票也是 404，而不是暴露存在性的 403。
    vote = await client.post(f"/api/v1/posts/{post_id}/vote")
    assert vote.status_code == 404
    assert vote.json()["code"] == "POST_NOT_FOUND"

    await login(client, ADMIN_EMAIL)
    assert (await client.get(f"/api/v1/posts/{post_id}")).status_code == 200


async def test_authors_and_tag_counts_only_cover_viewable_boards(
    client: AsyncClient, sqlite_conn
) -> None:
    public = insert_board(sqlite_conn, slug="public", name="公开看板")
    secret = insert_board(
        sqlite_conn,
        slug="secret",
        name="管理员可见",
        permissions={"view": "admin", "act": "admin"},
    )
    insert_post(
        sqlite_conn,
        board_id=public,
        title="公开反馈",
        created_at=NOW,
        anonymous_name="公开作者",
    )
    insert_post(
        sqlite_conn,
        board_id=secret,
        title="秘密反馈",
        created_at=NOW,
        anonymous_name="秘密作者",
    )
    await client.post(
        "/api/v1/boards/public/posts",
        json={"title": "带标签", "content": doc(), "tags": ["导出"]},
    )

    authors = (await client.get("/api/v1/posts/authors")).json()
    assert [item["name"] for item in authors] == ["公开作者"]

    tags = (await client.get("/api/v1/tags", params={"include_custom": "true"})).json()
    counts = {item["name"]: item["post_count"] for item in tags}
    # 隐藏看板里的反馈不计入使用数（这里隐藏看板本来就 0 个带该标签，同样不泄露）
    assert counts.get("导出", 0) == 1


async def test_hidden_board_posts_do_not_count_in_tag_usage(
    client: AsyncClient, sqlite_conn
) -> None:
    secret = insert_board(
        sqlite_conn,
        slug="secret",
        name="管理员可见",
        permissions={"view": "admin", "act": "admin"},
    )
    insert_post(
        sqlite_conn,
        board_id=secret,
        title="秘密反馈",
        created_at=NOW,
    )
    sqlite_conn.execute(
        "INSERT INTO tags (name, normalized, is_builtin) VALUES ('导出', '导出', 1)"
    )
    tag_id = sqlite_conn.execute(
        "SELECT id FROM tags WHERE normalized = '导出'"
    ).fetchone()[0]
    post_id = sqlite_conn.execute("SELECT id FROM posts LIMIT 1").fetchone()[0]
    sqlite_conn.execute(
        "INSERT INTO post_tags (post_id, tag_id) VALUES (?, ?)", (post_id, tag_id)
    )
    sqlite_conn.commit()

    tags = (await client.get("/api/v1/tags")).json()
    assert {item["name"]: item["post_count"] for item in tags} == {"导出": 0}

    await login(client, ADMIN_EMAIL)
    admin_tags = (await client.get("/api/v1/tags")).json()
    assert {item["name"]: item["post_count"] for item in admin_tags} == {"导出": 1}


async def test_dashboard_counts_and_recent_respect_view(
    client: AsyncClient, boards: dict[str, int]
) -> None:
    anonymous = (await client.get("/api/v1/dashboard")).json()
    assert anonymous["counts"]["posts"] == 1
    assert anonymous["counts"]["boards"] == 1
    assert [item["board_slug"] for item in anonymous["recent_posts"]] == ["public"]

    await login(client, USER_EMAIL)
    as_user = (await client.get("/api/v1/dashboard")).json()
    assert as_user["counts"]["posts"] == 2
    assert as_user["counts"]["boards"] == 2

    await login(client, ADMIN_EMAIL)
    as_admin = (await client.get("/api/v1/dashboard")).json()
    assert as_admin["counts"]["posts"] == 3
    assert as_admin["counts"]["boards"] == 3
