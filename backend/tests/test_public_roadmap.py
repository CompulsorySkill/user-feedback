"""公开路线图：匿名可读、只含已发布项、关联反馈按身份过滤、不返回任何计数。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import (
    insert_board,
    insert_post,
    insert_requirement,
    insert_user,
    link_requirement,
)

BASE = datetime(2026, 4, 1, 12, 0, 0)
PUBLIC_FIELDS = {"id", "title", "status", "priority", "updated_at"}


@pytest.fixture(autouse=True)
def _disable_rate_limit() -> None:
    settings.rate_limit_enabled = False


async def test_only_public_items_are_listed(client: AsyncClient, sqlite_conn) -> None:
    insert_requirement(
        sqlite_conn,
        title="已上线",
        status="completed",
        is_public=True,
        completed_at=BASE,
    )
    insert_requirement(sqlite_conn, title="在做", status="started", is_public=True)
    insert_requirement(sqlite_conn, title="已计划", is_public=True, priority="high")
    insert_requirement(sqlite_conn, title="内部草稿", is_public=False)

    body = (await client.get("/api/v1/roadmap")).json()

    assert [item["title"] for item in body["planned"]] == ["已计划"]
    assert [item["title"] for item in body["started"]] == ["在做"]
    assert [item["title"] for item in body["completed"]] == ["已上线"]
    assert body["completed_next_cursor"] is None
    # 不带任何计数，只暴露卡片字段。
    assert set(body["planned"][0]) == PUBLIC_FIELDS


async def test_columns_sorted_by_priority_then_recency(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_requirement(
        sqlite_conn, title="低-新", priority="low", is_public=True, created_at=BASE
    )
    insert_requirement(
        sqlite_conn,
        title="高-旧",
        priority="high",
        is_public=True,
        created_at=BASE - timedelta(days=2),
    )
    insert_requirement(
        sqlite_conn,
        title="中",
        priority="medium",
        is_public=True,
        created_at=BASE - timedelta(days=1),
    )

    body = (await client.get("/api/v1/roadmap")).json()

    assert [item["title"] for item in body["planned"]] == ["高-旧", "中", "低-新"]


async def test_private_or_missing_item_is_404(client: AsyncClient, sqlite_conn) -> None:
    private = insert_requirement(sqlite_conn, title="内部")
    published = insert_requirement(sqlite_conn, title="公开", is_public=True)

    hidden = await client.get(f"/api/v1/roadmap/{private}")
    assert hidden.status_code == 404
    assert hidden.json()["code"] == "REQUIREMENT_NOT_FOUND"

    missing = await client.get("/api/v1/roadmap/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404
    assert missing.json()["code"] == "REQUIREMENT_NOT_FOUND"

    visible = await client.get(f"/api/v1/roadmap/{published}")
    assert visible.status_code == 200
    assert visible.json()["title"] == "公开"


async def test_unpublishing_hides_detail(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email="admin@example.com", role="admin")
    requirement = insert_requirement(sqlite_conn, title="先公开", is_public=True)
    assert (await client.get(f"/api/v1/roadmap/{requirement}")).status_code == 200

    sqlite_conn.execute(
        "UPDATE requirements SET is_public = 0 WHERE id = ?", (requirement,)
    )
    sqlite_conn.commit()

    assert (await client.get(f"/api/v1/roadmap/{requirement}")).status_code == 404


async def test_related_posts_filtered_by_board_visibility(
    client: AsyncClient, sqlite_conn
) -> None:
    open_board = insert_board(sqlite_conn, slug="product", name="公开看板")
    secret_board = insert_board(
        sqlite_conn, slug="secret", name="隐藏看板", permissions={"view": "admin"}
    )
    visible_post = insert_post(
        sqlite_conn, board_id=open_board, title="公开来源", created_at=BASE
    )
    hidden_post = insert_post(
        sqlite_conn,
        board_id=secret_board,
        title="隐藏来源",
        created_at=BASE - timedelta(minutes=1),
    )
    requirement = insert_requirement(sqlite_conn, title="跨看板需求", is_public=True)
    link_requirement(sqlite_conn, post_id=visible_post, requirement_id=requirement)
    link_requirement(sqlite_conn, post_id=hidden_post, requirement_id=requirement)

    body = (await client.get(f"/api/v1/roadmap/{requirement}")).json()

    assert [item["title"] for item in body["related_posts"]] == ["公开来源"]
    assert body["related_next_cursor"] is None
    # 关联反馈的引用同样不带计数。
    assert set(body["related_posts"][0]) == {
        "post_id",
        "title",
        "board_slug",
        "category",
        "status",
    }


async def test_completed_list_paginates_with_cursor(
    client: AsyncClient, sqlite_conn
) -> None:
    for index in range(25):
        insert_requirement(
            sqlite_conn,
            title=f"已完成 {index:02d}",
            status="completed",
            is_public=True,
            created_at=BASE,
            completed_at=BASE - timedelta(hours=index),
        )

    first = (await client.get("/api/v1/roadmap")).json()
    assert len(first["completed"]) == 20
    assert first["completed_next_cursor"]

    second = (
        await client.get(
            "/api/v1/roadmap",
            params={"completed_cursor": first["completed_next_cursor"]},
        )
    ).json()
    assert len(second["completed"]) == 5
    assert second["completed_next_cursor"] is None
    # 没有重复、按完成时间倒序。
    titles = [item["title"] for item in first["completed"] + second["completed"]]
    assert len(titles) == len(set(titles)) == 25
    assert titles[0] == "已完成 00"

    bad = await client.get(
        "/api/v1/roadmap", params={"completed_cursor": "not-a-cursor"}
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "INVALID_CURSOR"


async def test_requirement_content_is_rendered_as_is(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email="admin@example.com", role="admin")
    content = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "方案说明"}],
            }
        ],
    }
    requirement = insert_requirement(sqlite_conn, title="带正文", is_public=True)
    sqlite_conn.execute(
        "UPDATE requirements SET content = ? WHERE id = ?",
        (
            '{"type": "doc", "content": [{"type": "paragraph", '
            '"content": [{"type": "text", "text": "方案说明"}]}]}',
            requirement,
        ),
    )
    sqlite_conn.commit()

    body = (await client.get(f"/api/v1/roadmap/{requirement}")).json()

    assert body["content"] == content
    # updated_at 是公开字段，但绝不能出现作者 / 指派人 / 计数。
    assert "assignees" not in body
    assert "post_count" not in body
    assert "is_public" not in body
