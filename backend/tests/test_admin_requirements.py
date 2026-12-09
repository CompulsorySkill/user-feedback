"""需求项管理 API：权限、状态机、指派 / 认领、关联反馈与审计。"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.conftest import (
    TEST_SSO_SECRET,
    insert_board,
    insert_post,
    insert_user,
)

ADMIN_EMAIL = "admin@example.com"
USER_EMAIL = "user@example.com"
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


async def _admin(client: AsyncClient, sqlite_conn, email: str = ADMIN_EMAIL) -> int:
    user_id = insert_user(sqlite_conn, email=email, display_name="Admin", role="admin")
    await login(client, email)
    return user_id


async def test_requires_admin(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=USER_EMAIL)

    anonymous = await client.get("/api/v1/admin/requirements")
    assert anonymous.status_code == 403
    assert anonymous.json()["code"] == "ADMIN_REQUIRED"

    await login(client, USER_EMAIL)
    ordinary = await client.get("/api/v1/admin/requirements")
    assert ordinary.status_code == 403


async def test_create_and_read_detail(client: AsyncClient, sqlite_conn) -> None:
    await _admin(client, sqlite_conn)
    board = insert_board(sqlite_conn)
    post_id = insert_post(
        sqlite_conn, board_id=board, title="导出需求", created_at=BASE
    )

    created = await client.post(
        "/api/v1/admin/requirements",
        json={
            "title": "  支持导出 CSV  ",
            "priority": "high",
            "is_public": True,
            "post_ids": [str(uuid.UUID(post_id))],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["title"] == "支持导出 CSV"
    assert body["status"] == "planned"
    assert body["priority"] == "high"
    assert body["is_public"] is True
    assert body["post_count"] == 1
    assert [item["title"] for item in body["posts"]] == ["导出需求"]
    assert body["assignees"] == []

    fetched = await client.get(f"/api/v1/admin/requirements/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]


async def test_status_machine(client: AsyncClient, sqlite_conn) -> None:
    admin_id = await _admin(client, sqlite_conn)
    created = (
        await client.post("/api/v1/admin/requirements", json={"title": "状态机"})
    ).json()
    requirement_id = created["id"]

    # 不允许 planned 直接跳 completed。
    jump = await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "completed"},
    )
    assert jump.status_code == 409
    assert jump.json()["code"] == "REQUIREMENT_STATUS_INVALID"

    started = await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "started"},
    )
    assert started.status_code == 200
    assert started.json()["started_at"] is not None
    first_started_at = started.json()["started_at"]

    # 回退再进入 started 不覆盖首次开工时间。
    await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "planned"},
    )
    again = await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "started"},
    )
    assert again.json()["started_at"] == first_started_at

    completed = await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["completed_at"] is not None
    assert completed.json()["completed_by_name"] == "Admin"

    reopened = await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "started"},
    )
    body = reopened.json()
    assert body["status"] == "started"
    assert body["completed_at"] is None
    assert body["completed_by_name"] is None
    assert body["started_at"] is not None

    logs = await client.get(
        "/api/v1/admin/audit-logs", params={"action": "requirement.status"}
    )
    item = logs.json()["items"][0]
    assert item["detail"]["to"] == "started"
    assert item["detail"]["from"] == "completed"
    assert admin_id is not None


async def test_assignees_and_claim(client: AsyncClient, sqlite_conn) -> None:
    admin_id = await _admin(client, sqlite_conn)
    other_id = insert_user(
        sqlite_conn, email="other@example.com", display_name="Other", role="admin"
    )
    plain_id = insert_user(sqlite_conn, email="plain@example.com")
    created = (
        await client.post("/api/v1/admin/requirements", json={"title": "指派"})
    ).json()
    requirement_id = created["id"]

    assigned = await client.put(
        f"/api/v1/admin/requirements/{requirement_id}/assignees",
        json={"user_ids": [admin_id, other_id]},
    )
    assert assigned.status_code == 200
    assert {item["user_id"] for item in assigned.json()["assignees"]} == {
        admin_id,
        other_id,
    }

    # 普通用户不能被指派。
    rejected = await client.put(
        f"/api/v1/admin/requirements/{requirement_id}/assignees",
        json={"user_ids": [plain_id]},
    )
    assert rejected.status_code == 422
    assert rejected.json()["code"] == "ASSIGNEE_NOT_FOUND"

    # 全量替换：只剩一个人。
    replaced = await client.put(
        f"/api/v1/admin/requirements/{requirement_id}/assignees",
        json={"user_ids": [other_id]},
    )
    assert [item["user_id"] for item in replaced.json()["assignees"]] == [other_id]

    # 认领（幂等）与退出。
    claimed = await client.post(f"/api/v1/admin/requirements/{requirement_id}/claim")
    assert claimed.status_code == 200
    again = await client.post(f"/api/v1/admin/requirements/{requirement_id}/claim")
    assert len(again.json()["assignees"]) == 2
    left = await client.delete(f"/api/v1/admin/requirements/{requirement_id}/claim")
    assert [item["user_id"] for item in left.json()["assignees"]] == [other_id]

    # 已完成项不能再认领。
    await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "started"},
    )
    await client.post(
        f"/api/v1/admin/requirements/{requirement_id}/status",
        json={"status": "completed"},
    )
    blocked = await client.post(f"/api/v1/admin/requirements/{requirement_id}/claim")
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "REQUIREMENT_COMPLETED"


async def test_link_posts_replaces_set(client: AsyncClient, sqlite_conn) -> None:
    await _admin(client, sqlite_conn)
    board = insert_board(sqlite_conn)
    first = insert_post(sqlite_conn, board_id=board, title="一", created_at=BASE)
    second = insert_post(
        sqlite_conn, board_id=board, title="二", created_at=BASE - timedelta(days=1)
    )
    created = (
        await client.post(
            "/api/v1/admin/requirements",
            json={"title": "聚合", "post_ids": [str(uuid.UUID(first))]},
        )
    ).json()

    replaced = await client.put(
        f"/api/v1/admin/requirements/{created['id']}/posts",
        json={"post_ids": [str(uuid.UUID(second))]},
    )
    assert replaced.status_code == 200
    assert [item["post_id"] for item in replaced.json()["posts"]] == [
        str(uuid.UUID(second))
    ]

    missing = await client.put(
        f"/api/v1/admin/requirements/{created['id']}/posts",
        json={"post_ids": [str(uuid.uuid4())]},
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "POST_NOT_FOUND"


async def test_list_filters(client: AsyncClient, sqlite_conn) -> None:
    admin_id = await _admin(client, sqlite_conn)
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="来源", created_at=BASE)

    mine = (
        await client.post(
            "/api/v1/admin/requirements",
            json={
                "title": "我的高优先",
                "priority": "high",
                "assignee_ids": [admin_id],
            },
        )
    ).json()
    await client.post(
        "/api/v1/admin/requirements",
        json={
            "title": "公开的无人需求",
            "is_public": True,
            "post_ids": [str(uuid.UUID(post_id))],
        },
    )

    by_priority = await client.get(
        "/api/v1/admin/requirements", params={"priority": "high"}
    )
    assert [item["title"] for item in by_priority.json()["items"]] == ["我的高优先"]

    by_assignee = await client.get(
        "/api/v1/admin/requirements", params={"assignee": "me"}
    )
    assert [item["id"] for item in by_assignee.json()["items"]] == [mine["id"]]

    unassigned = await client.get(
        "/api/v1/admin/requirements", params={"assignee": "unassigned"}
    )
    assert [item["title"] for item in unassigned.json()["items"]] == ["公开的无人需求"]

    published = await client.get(
        "/api/v1/admin/requirements", params={"is_public": "true"}
    )
    assert [item["title"] for item in published.json()["items"]] == ["公开的无人需求"]

    by_post = await client.get(
        "/api/v1/admin/requirements", params={"post": str(uuid.UUID(post_id))}
    )
    assert [item["title"] for item in by_post.json()["items"]] == ["公开的无人需求"]

    by_query = await client.get("/api/v1/admin/requirements", params={"q": "无人"})
    assert [item["title"] for item in by_query.json()["items"]] == ["公开的无人需求"]


async def test_delete_cascades_links(client: AsyncClient, sqlite_conn) -> None:
    await _admin(client, sqlite_conn)
    board = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board, title="来源", created_at=BASE)
    created = (
        await client.post(
            "/api/v1/admin/requirements",
            json={"title": "要删的", "post_ids": [str(uuid.UUID(post_id))]},
        )
    ).json()

    deleted = await client.delete(f"/api/v1/admin/requirements/{created['id']}")
    assert deleted.status_code == 204
    assert (
        await client.get(f"/api/v1/admin/requirements/{created['id']}")
    ).status_code == 404

    detail = (await client.get(f"/api/v1/posts/{post_id}")).json()
    assert detail["requirements"] == []
    # 分类不受影响（需求项是另一层事实）。
    assert detail["category"] is None
    assert detail["status"] == "open"


async def test_rejects_invalid_content_media(client: AsyncClient, sqlite_conn) -> None:
    await _admin(client, sqlite_conn)
    # 反馈图片不能直接塞进需求项正文：purpose 不匹配。
    content = {
        "type": "doc",
        "content": [
            {
                "type": "image",
                "attrs": {"src": "uploads/2026/01/notmine.png", "alt": None},
            }
        ],
    }

    response = await client.post(
        "/api/v1/admin/requirements",
        json={"title": "带图", "content": content},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_CONTENT"
