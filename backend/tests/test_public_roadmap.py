"""公开路线图：匿名可读、只含已发布项、关联反馈按身份过滤、不返回任何计数。"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import (
    TEST_SSO_SECRET,
    insert_board,
    insert_post,
    insert_requirement,
    insert_requirement_assignee,
    insert_user,
    link_requirement,
)

BASE = datetime(2026, 4, 1, 12, 0, 0)
PUBLIC_FIELDS = {
    "id",
    "title",
    "status",
    "priority",
    "assignees",
    "assigned_to_me",
    "updated_at",
}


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
        "board_name",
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
    # 公开字段到此为止：没有计数，也不暴露 is_public 开关本身。
    assert "post_count" not in body
    assert "is_public" not in body


async def test_public_items_expose_assignee_names_without_email(
    client: AsyncClient, sqlite_conn
) -> None:
    """卡片带上指派人，但只给展示名：邮箱回落到 @ 前的部分。"""
    insert_user(sqlite_conn, email="chenyi@example.com", display_name="陈亦")
    insert_user(sqlite_conn, email="nobody@example.com")
    requirement = insert_requirement(
        sqlite_conn, title="在做", status="started", is_public=True
    )
    insert_requirement_assignee(
        sqlite_conn, requirement_id=requirement, user_id=1, name="陈亦"
    )
    insert_requirement_assignee(
        sqlite_conn, requirement_id=requirement, user_id=2, name="nobody@example.com"
    )

    body = (await client.get("/api/v1/roadmap")).json()
    detail = (await client.get(f"/api/v1/roadmap/{requirement}")).json()

    assert body["started"][0]["assignees"] == ["陈亦", "nobody"]
    assert detail["assignees"] == ["陈亦", "nobody"]
    assert "@" not in str(detail["assignees"])
    # 指派人只给名字，不带 id。
    assert set(body["started"][0]) == PUBLIC_FIELDS


async def test_assigned_to_me_only_set_for_the_claiming_admin(
    client: AsyncClient, sqlite_conn
) -> None:
    """管理员在公开页直接操作要能分清「我的」：匿名看到 false，认领人看到 true。"""
    insert_user(sqlite_conn, email="admin@example.com", role="admin")
    requirement = insert_requirement(
        sqlite_conn, title="在做", status="started", is_public=True
    )

    anonymous = (await client.get(f"/api/v1/roadmap/{requirement}")).json()
    assert anonymous["assigned_to_me"] is False

    await login(client, "admin@example.com")
    claimed = await client.post(f"/api/v1/admin/requirements/{requirement}/claim")
    assert claimed.status_code == 200

    detail = (await client.get(f"/api/v1/roadmap/{requirement}")).json()
    listed = (await client.get("/api/v1/roadmap")).json()
    assert detail["assigned_to_me"] is True
    assert listed["started"][0]["assigned_to_me"] is True

    await client.delete(f"/api/v1/admin/requirements/{requirement}/claim")
    after = (await client.get(f"/api/v1/roadmap/{requirement}")).json()
    assert after["assigned_to_me"] is False
