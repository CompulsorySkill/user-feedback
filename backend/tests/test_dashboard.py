"""首页聚合端点：计数口径与公开访问。"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.repositories.dashboard import DashboardRepository
from app.services.dashboard import RECENT_WINDOW
from tests.conftest import (
    TEST_SSO_SECRET,
    insert_announcement,
    insert_board,
    insert_changelog,
    insert_post,
)

BASE = datetime(2026, 5, 1, 12, 0, 0, tzinfo=UTC)
ADMIN_EMAIL = "admin@example.com"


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


async def test_empty_database_returns_zeros(client: AsyncClient) -> None:
    response = await client.get("/api/v1/dashboard")

    assert response.status_code == 200
    assert response.json()["counts"] == {
        "posts": 0,
        "unclosed": 0,
        "recent": 0,
        "boards": 0,
    }


async def test_counts_by_status_board_and_recency(
    client: AsyncClient, sqlite_conn
) -> None:
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    insert_board(sqlite_conn, slug="bugs", name="问题反馈")
    now = datetime.now(UTC)

    for status in ("open", "planned", "in_progress", "completed"):
        insert_post(
            sqlite_conn,
            board_id=board,
            title=f"{status} 的反馈",
            created_at=now - timedelta(days=30),
            status=status,
        )
    insert_post(
        sqlite_conn,
        board_id=board,
        title="已关闭的反馈",
        created_at=now - timedelta(days=30),
        status="closed",
    )
    # 近 7 天内新增两条（其中一条也关闭，仍然计入 recent，但不计入 unclosed）
    insert_post(
        sqlite_conn,
        board_id=board,
        title="昨天的新反馈",
        created_at=now - timedelta(days=1),
        status="open",
    )
    insert_post(
        sqlite_conn,
        board_id=board,
        title="三天前关闭的新反馈",
        created_at=now - timedelta(days=3),
        status="closed",
    )

    response = await client.get("/api/v1/dashboard")

    assert response.status_code == 200
    assert response.json()["counts"] == {
        "posts": 7,
        # `completed` 现在是终态分类 → status=closed，因此不再是「未关闭」。
        "unclosed": 4,
        "recent": 2,
        "boards": 2,
    }


async def test_recent_window_is_rolling_7_days(
    client: AsyncClient, sqlite_conn
) -> None:
    board = insert_board(sqlite_conn)
    now = datetime.now(UTC)
    # 6 天 23 小时算「近 7 天」，7 天 1 小时不算；都不依赖自然周。
    insert_post(
        sqlite_conn,
        board_id=board,
        title="窗口内",
        created_at=now - timedelta(days=6, hours=23),
    )
    insert_post(
        sqlite_conn,
        board_id=board,
        title="窗口外",
        created_at=now - timedelta(days=7, hours=1),
    )

    counts = (await client.get("/api/v1/dashboard")).json()["counts"]

    assert counts["recent"] == 1
    assert counts["posts"] == 2


async def test_unrecognized_visitor_can_read_dashboard(client: AsyncClient) -> None:
    response = await client.get("/api/v1/dashboard")

    assert response.status_code == 200
    # 读路径不该顺手签发匿名身份
    assert "set-cookie" not in response.headers


async def test_recent_window_boundary_inclusive(
    sqlite_conn, session: AsyncSession
) -> None:
    board_id = insert_board(sqlite_conn)

    insert_post(
        sqlite_conn,
        board_id=board_id,
        title="恰好 7 天前",
        created_at=BASE - RECENT_WINDOW,
    )
    insert_post(
        sqlite_conn,
        board_id=board_id,
        title="7 天零 1 秒前",
        created_at=BASE - RECENT_WINDOW - timedelta(seconds=1),
    )

    _, _, recent = await DashboardRepository(session).count_posts(
        since=BASE.replace(tzinfo=None) - RECENT_WINDOW
    )

    assert recent == 1


@pytest.mark.parametrize("category", [None, "backlog", "planned", "started"])
async def test_unclosed_counts_everything_but_terminal(
    client: AsyncClient, sqlite_conn, category: str | None
) -> None:
    board = insert_board(sqlite_conn)
    insert_post(
        sqlite_conn,
        board_id=board,
        title="一条反馈",
        created_at=datetime.now(UTC) - timedelta(days=1),
        category=category,
    )

    counts = (await client.get("/api/v1/dashboard")).json()["counts"]

    assert counts["unclosed"] == 1


async def test_recent_posts_are_newest_first_and_capped(
    client: AsyncClient, sqlite_conn
) -> None:
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    other = insert_board(sqlite_conn, slug="bugs", name="问题反馈")
    now = datetime.now(UTC)
    for index in range(10):
        insert_post(
            sqlite_conn,
            board_id=board if index % 2 == 0 else other,
            title=f"反馈 {index}",
            created_at=now - timedelta(hours=index),
        )

    body = (await client.get("/api/v1/dashboard")).json()

    titles = [item["title"] for item in body["recent_posts"]]
    assert titles == [f"反馈 {index}" for index in range(8)]
    # 跨看板：两条看板信息都要在摘要里
    assert {item["board_slug"] for item in body["recent_posts"]} == {"product", "bugs"}
    assert body["recent_posts"][0]["board_name"] == "功能建议"


async def test_recent_posts_never_expose_contact(
    client: AsyncClient, sqlite_conn
) -> None:
    board = insert_board(sqlite_conn)
    post_id = insert_post(
        sqlite_conn,
        board_id=board,
        title="填了联系方式",
        created_at=datetime.now(UTC) - timedelta(hours=1),
    )
    sqlite_conn.execute(
        "UPDATE posts SET contact = ? WHERE id = ?", ("13800000000", post_id)
    )
    sqlite_conn.commit()

    body = (await client.get("/api/v1/dashboard")).json()

    assert "contact" not in body["recent_posts"][0]


async def test_dashboard_does_not_ship_boards_anymore(client: AsyncClient) -> None:
    """首页不再展示看板板块，端点也不再返回看板列表（看板数仍在 counts 里）。"""
    body = (await client.get("/api/v1/dashboard")).json()

    assert "boards" not in body
    assert "boards" in body["counts"]


async def test_announcements_put_pinned_first_and_hide_drafts(
    client: AsyncClient, sqlite_conn
) -> None:
    now = datetime.now(UTC)
    insert_announcement(sqlite_conn, title="旧公告", created_at=now - timedelta(days=5))
    insert_announcement(
        sqlite_conn, title="置顶公告", created_at=now - timedelta(days=9), pinned=True
    )
    insert_announcement(sqlite_conn, title="新公告", created_at=now - timedelta(days=1))
    insert_announcement(sqlite_conn, title="草稿公告", created_at=now, published=False)
    insert_announcement(
        sqlite_conn,
        title="草稿置顶",
        created_at=now,
        published=False,
        pinned=True,
    )

    body = (await client.get("/api/v1/dashboard")).json()

    assert [item["title"] for item in body["announcements"]] == [
        "置顶公告",
        "新公告",
        "旧公告",
    ]


async def test_admin_does_not_see_draft_announcements_on_dashboard(
    client: AsyncClient, sqlite_conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "admin_emails", ADMIN_EMAIL)
    now = datetime.now(UTC)
    insert_announcement(sqlite_conn, title="已发布公告", created_at=now)
    insert_announcement(sqlite_conn, title="草稿公告", created_at=now, published=False)
    await login(client, ADMIN_EMAIL)

    body = (await client.get("/api/v1/dashboard")).json()

    assert [item["title"] for item in body["announcements"]] == ["已发布公告"]


async def test_changelogs_are_published_only_newest_first_and_capped(
    client: AsyncClient, sqlite_conn
) -> None:
    now = datetime.now(UTC)
    for index in range(7):
        insert_changelog(
            sqlite_conn,
            title=f"版本 {index}",
            created_at=now - timedelta(hours=index),
        )
    insert_changelog(
        sqlite_conn,
        title="未发布草稿",
        created_at=now,
        published=False,
    )

    body = (await client.get("/api/v1/dashboard")).json()

    assert [item["title"] for item in body["changelogs"]] == [
        f"版本 {index}" for index in range(5)
    ]


async def test_empty_database_has_no_announcements_or_changelogs(
    client: AsyncClient,
) -> None:
    body = (await client.get("/api/v1/dashboard")).json()

    assert body["announcements"] == []
    assert body["changelogs"] == []
