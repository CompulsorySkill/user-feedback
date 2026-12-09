"""反馈分类：status 由 category 派生、列表筛选与详情里的相关需求项。"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import (
    TEST_SSO_SECRET,
    insert_board,
    insert_post,
    insert_requirement,
    insert_user,
    link_requirement,
)

ADMIN_EMAIL = "admin@example.com"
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


async def test_status_is_derived_from_category(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="派生", created_at=BASE)
    await login(client, ADMIN_EMAIL)

    non_terminal = {
        None: "open",
        "backlog": "open",
        "planned": "open",
        "started": "open",
        "completed": "closed",
        "not_planned": "closed",
        "duplicate": "closed",
    }
    for category, expected_status in non_terminal.items():
        response = await client.patch(
            f"/api/v1/posts/{post_id}/category", json={"category": category}
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["category"] == category
        assert body["status"] == expected_status


async def test_category_is_admin_only(client: AsyncClient, sqlite_conn) -> None:
    author = insert_user(sqlite_conn, email="alice@example.com")
    board = insert_board(sqlite_conn)
    post_id = insert_post(
        sqlite_conn,
        board_id=board,
        title="作者不能改分类",
        created_at=BASE,
        author_id=author,
    )
    await login(client, "alice@example.com")

    response = await client.patch(
        f"/api/v1/posts/{post_id}/category", json={"category": "planned"}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


async def test_category_filter_includes_unclassified(
    client: AsyncClient, sqlite_conn
) -> None:
    board = insert_board(sqlite_conn)
    insert_post(
        sqlite_conn,
        board_id=board,
        title="未分类",
        created_at=BASE,
    )
    insert_post(
        sqlite_conn,
        board_id=board,
        title="已计划",
        created_at=BASE - timedelta(minutes=1),
        category="planned",
    )
    insert_post(
        sqlite_conn,
        board_id=board,
        title="重复",
        created_at=BASE - timedelta(minutes=2),
        category="duplicate",
    )

    unclassified = await client.get(
        "/api/v1/posts", params=[("category", "unclassified")]
    )
    assert [item["title"] for item in unclassified.json()["items"]] == ["未分类"]

    mixed = await client.get(
        "/api/v1/posts", params=[("category", "planned"), ("category", "duplicate")]
    )
    assert [item["title"] for item in mixed.json()["items"]] == ["已计划", "重复"]

    invalid = await client.get("/api/v1/posts", params={"category": "done"})
    assert invalid.status_code == 422


async def test_detail_exposes_requirements_by_visibility(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="来源", created_at=BASE)
    public = insert_requirement(
        sqlite_conn, title="公开需求", priority="high", is_public=True
    )
    private = insert_requirement(sqlite_conn, title="内部需求")
    link_requirement(sqlite_conn, post_id=post_id, requirement_id=public)
    link_requirement(sqlite_conn, post_id=post_id, requirement_id=private)

    anonymous = (await client.get(f"/api/v1/posts/{post_id}")).json()
    assert [item["title"] for item in anonymous["requirements"]] == ["公开需求"]
    assert anonymous["can_manage_requirements"] is False
    assert anonymous["can_manage_category"] is False

    await login(client, ADMIN_EMAIL)
    admin_view = (await client.get(f"/api/v1/posts/{post_id}")).json()
    assert [item["title"] for item in admin_view["requirements"]] == [
        "公开需求",
        "内部需求",
    ]
    assert admin_view["can_manage_requirements"] is True
    assert admin_view["can_manage_category"] is True


async def test_detail_no_longer_returns_task_fields(
    client: AsyncClient, sqlite_conn
) -> None:
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="无任务", created_at=BASE)

    body = (await client.get(f"/api/v1/posts/{post_id}")).json()

    assert "task" not in body
    assert "can_accept_task" not in body
    assert "can_complete_task" not in body
    assert body["requirements"] == []


async def test_requirement_link_shows_in_post_list_count(
    client: AsyncClient, sqlite_conn
) -> None:
    """列表接口不返回需求项（避免 N+1），只验证摘要不受影响。"""
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="摘要", created_at=BASE)
    requirement = insert_requirement(sqlite_conn, title="需求")
    link_requirement(sqlite_conn, post_id=post_id, requirement_id=requirement)
    await login(client, ADMIN_EMAIL)

    body = (await client.get("/api/v1/posts")).json()
    item = body["items"][0]
    assert item["status"] == "open"
    assert item["category"] is None
    assert "requirements" not in item
    assert uuid.UUID(item["id"]) == uuid.UUID(post_id)


def test_derived_status_ignores_timezone() -> None:
    """派生规则是纯函数，与当前时间无关（作者关闭时间只看是否为空）。"""
    from app.models.post import status_for

    assert status_for(None, None) == "open"
    assert status_for("started", None) == "open"
    assert status_for("started", datetime.now(UTC)) == "closed"
    assert status_for("duplicate", None) == "closed"
    assert status_for("completed", None) == "closed"
