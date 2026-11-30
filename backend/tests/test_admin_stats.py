"""管理端数据统计端点：权限、窗口校验、零填充与口径固定。"""

from __future__ import annotations

import time
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.repositories.stats import day_span
from tests.conftest import (
    TEST_SSO_SECRET,
    insert_board,
    insert_comment,
    insert_mention,
    insert_post,
    insert_task,
    insert_user,
    insert_vote,
)

STATUS_ORDER = ("open", "planned", "in_progress", "completed", "closed")
ADMIN_EMAIL = "admin@example.com"
USER_EMAIL = "user@example.com"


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


async def test_requires_admin(client: AsyncClient, sqlite_conn) -> None:
    anonymous = await client.get("/api/v1/admin/stats")
    assert anonymous.status_code == 403

    insert_user(sqlite_conn, email=USER_EMAIL, role="user")
    await login(client, USER_EMAIL)
    ordinary = await client.get("/api/v1/admin/stats")
    assert ordinary.status_code == 403
    assert ordinary.json()["code"] == "ADMIN_REQUIRED"


async def test_default_window_shape(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)

    response = await client.get("/api/v1/admin/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["days"] == 30
    assert body["counts"] == {
        "posts": 0,
        "unclosed": 0,
        "closed": 0,
        "recent": 0,
        "active_users": 0,
        "active_anonymous": 0,
        "tasks_open": 0,
        "tasks_done": 0,
    }
    # 活跃曲线与趋势同长度、同样零填充（按人拆开，全为空时 counts 也是空字典）。
    assert len(body["active_user_series"]) == len(body["series"]) == 30
    assert all(point["counts"] == {} for point in body["active_user_series"])
    assert body["task_series"] == [
        {"date": point["date"], "accepted": 0, "completed": 0}
        for point in body["series"]
    ]
    assert body["task_assignees"] == []
    assert body["top_users"] == []
    assert body["tasks"] == {
        "total": 0,
        "open": 0,
        "done": 0,
        "pending": 0,
        "completion_rate": 0.0,
        "avg_days": None,
    }
    # 零填充：长度等于窗口，日期连续，最后一天是今天（UTC）。
    assert len(body["series"]) == 30
    dates = [item["date"] for item in body["series"]]
    assert dates == sorted(dates)
    assert dates[-1] == datetime.now(UTC).date().isoformat()
    assert all(item["count"] == 0 for item in body["series"])
    # 状态档位恒定，缺的填 0，顺序固定。
    assert [item["status"] for item in body["status_breakdown"]] == list(STATUS_ORDER)
    assert all(item["count"] == 0 for item in body["status_breakdown"])
    # 没有看板时列表为空。
    assert body["board_breakdown"] == []


@pytest.mark.parametrize("days", [1, 6, 31, 365, 0])
async def test_rejects_other_windows(
    client: AsyncClient, sqlite_conn, days: int
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)

    response = await client.get("/api/v1/admin/stats", params={"days": days})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_STATS_WINDOW"


async def test_counts_and_series_follow_days(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    now = datetime.now(UTC)

    insert_post(
        sqlite_conn,
        board_id=board,
        title="今天",
        created_at=now - timedelta(hours=1),
        status="open",
    )
    insert_post(
        sqlite_conn,
        board_id=board,
        title="五天前",
        created_at=now - timedelta(days=5),
        status="closed",
    )
    # 窗口外：10 天前，days=7 时既不在 series 里，也不在 recent 里。
    insert_post(
        sqlite_conn,
        board_id=board,
        title="十天前",
        created_at=now - timedelta(days=10),
        status="planned",
    )

    week = (await client.get("/api/v1/admin/stats", params={"days": 7})).json()
    assert week["counts"]["posts"] == 3
    assert week["counts"]["unclosed"] == 2
    assert week["counts"]["closed"] == 1
    # recent 仍是滚动 7×24h，与 days 无关：今天与五天前都算。
    assert week["counts"]["recent"] == 2
    assert sum(item["count"] for item in week["series"]) == 2
    assert len(week["series"]) == 7

    month = (await client.get("/api/v1/admin/stats", params={"days": 30})).json()
    assert len(month["series"]) == 30
    assert sum(item["count"] for item in month["series"]) == 3
    # 状态分布不随窗口变化（全量口径）。
    assert {item["status"]: item["count"] for item in month["status_breakdown"]} == {
        "open": 1,
        "planned": 1,
        "in_progress": 0,
        "completed": 0,
        "closed": 1,
    }


async def test_board_breakdown_includes_empty_boards(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    busy = insert_board(sqlite_conn, slug="busy", name="热闹的看板")
    quiet = insert_board(sqlite_conn, slug="quiet", name="没人的看板")
    insert_board(sqlite_conn, slug="zzz", name="空看板")
    now = datetime.now(UTC)

    for index in range(2):
        insert_post(
            sqlite_conn,
            board_id=busy,
            title=f"热闹 {index}",
            created_at=now - timedelta(days=index),
        )
    insert_post(
        sqlite_conn,
        board_id=quiet,
        title="唯一一条",
        created_at=now - timedelta(days=1),
    )

    body = (await client.get("/api/v1/admin/stats")).json()
    assert [(item["slug"], item["count"]) for item in body["board_breakdown"]] == [
        ("busy", 2),
        ("quiet", 1),
        ("zzz", 0),
    ]
    # 只带 slug / name / count，不泄露描述与权限阈值。
    assert set(body["board_breakdown"][0]) == {"slug", "name", "count"}


async def test_hidden_boards_are_counted(client: AsyncClient, sqlite_conn) -> None:
    """统计是管理员全量口径：隐藏看板的反馈照样计入，不做可见性过滤。"""
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    secret = insert_board(
        sqlite_conn,
        slug="secret",
        name="仅管理员",
        permissions={"view": "admin", "act": "admin"},
    )
    insert_post(
        sqlite_conn,
        board_id=secret,
        title="隐藏看板里的反馈",
        created_at=datetime.now(UTC) - timedelta(hours=2),
        status="open",
    )

    body = (await client.get("/api/v1/admin/stats")).json()

    assert body["counts"]["posts"] == 1
    assert sum(item["count"] for item in body["series"]) == 1
    assert body["board_breakdown"][0]["slug"] == "secret"


def test_day_span_is_contiguous() -> None:
    span = day_span(date(2026, 3, 2), 5)
    assert span == [
        date(2026, 2, 26),
        date(2026, 2, 27),
        date(2026, 2, 28),
        date(2026, 3, 1),
        date(2026, 3, 2),
    ]


async def _seed_activity(sqlite_conn, board_id: int) -> dict[str, int]:
    """两个登录用户 + 一个匿名访客的混合动作，供活跃用户口径用。"""
    ids = {
        "alice": insert_user(
            sqlite_conn, email="alice@example.com", display_name="Alice"
        ),
        "bob": insert_user(sqlite_conn, email="bob@example.com"),
    }
    now = datetime.now(UTC)
    post = insert_post(
        sqlite_conn,
        board_id=board_id,
        title="Alice 的反馈",
        created_at=now - timedelta(hours=2),
        author_id=ids["alice"],
    )
    insert_post(
        sqlite_conn,
        board_id=board_id,
        title="匿名反馈",
        created_at=now - timedelta(hours=3),
    )
    insert_comment(
        sqlite_conn,
        post_id=post,
        content={"type": "doc", "content": []},
        author_id=ids["alice"],
    )
    insert_vote(sqlite_conn, post_id=post, user_id=ids["bob"])
    insert_vote(sqlite_conn, post_id=post, anonymous_token="anon-x")
    return ids


async def test_active_users_only_count_login_users(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    await _seed_activity(sqlite_conn, board)

    body = (await client.get("/api/v1/admin/stats")).json()

    # Alice 发帖 + 评论、Bob 投票；匿名单独计数。同一人当天多次只算 1。
    assert body["counts"]["active_users"] == 2
    assert body["counts"]["active_anonymous"] == 1
    today = body["active_user_series"][-1]["counts"]
    # 两人都在 Top 5 里，各自一根柱；没有 Top 5 之外的人，所以没有 other。
    assert today == {
        "u" + str(body["top_users"][0]["user_id"]): 1,
        "u" + str(body["top_users"][1]["user_id"]): 1,
        "anonymous": 1,
    }
    assert "other" not in today
    assert len(body["active_user_series"]) == body["days"] == 30
    top = body["top_users"]
    assert [user["name"] for user in top] == ["Alice", "bob@example.com"]
    assert [user["actions"] for user in top] == [2, 1]
    # 活跃用户跟随窗口：把动作挪到窗口外就归零。
    assert body["counts"]["active_users"] == 2


async def test_active_users_follow_window(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    idle = insert_user(sqlite_conn, email="idle@example.com")
    insert_post(
        sqlite_conn,
        board_id=board,
        title="很久以前",
        created_at=datetime.now(UTC) - timedelta(days=60),
        author_id=idle,
    )

    week = (await client.get("/api/v1/admin/stats", params={"days": 7})).json()
    quarter = (await client.get("/api/v1/admin/stats", params={"days": 90})).json()

    assert week["counts"]["active_users"] == 0
    assert week["top_users"] == []
    assert quarter["counts"]["active_users"] == 1


async def test_task_stats(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    now = datetime.now(UTC)
    assignee = insert_user(sqlite_conn, email="doer@example.com", display_name="Doer")
    mentioned = insert_user(sqlite_conn, email="ping@example.com", display_name="Ping")

    done_post = insert_post(
        sqlite_conn,
        board_id=board,
        title="已完成",
        created_at=now - timedelta(days=3),
        status="completed",
    )
    open_post = insert_post(
        sqlite_conn,
        board_id=board,
        title="进行中",
        created_at=now - timedelta(days=2),
        status="in_progress",
    )
    pending_post = insert_post(
        sqlite_conn,
        board_id=board,
        title="只有 @ 没有接受",
        created_at=now - timedelta(days=1),
    )
    insert_task(
        sqlite_conn,
        post_id=done_post,
        assignee_id=assignee,
        assignee_name="Doer",
        accepted_at=now - timedelta(days=2),
        completed_at=now - timedelta(days=1),
    )
    insert_task(
        sqlite_conn,
        post_id=open_post,
        assignee_id=assignee,
        assignee_name="Doer",
        accepted_at=now - timedelta(days=1),
    )
    insert_mention(sqlite_conn, post_id=pending_post, user_id=mentioned)
    # 同一篇被 @ 两次也只是一条待认领。
    insert_mention(sqlite_conn, post_id=pending_post, user_id=assignee)

    body = (await client.get("/api/v1/admin/stats")).json()

    assert body["tasks"] == {
        "total": 2,
        "open": 1,
        "done": 1,
        "pending": 1,
        "completion_rate": 0.5,
        "avg_days": 1.0,
    }
    assert body["counts"]["tasks_open"] == 1
    assert body["counts"]["tasks_done"] == 1
    # 任务口径不随窗口变化。
    week = (await client.get("/api/v1/admin/stats", params={"days": 7})).json()
    assert week["tasks"] == body["tasks"]


async def test_feedback_blocks_filter_by_board(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    product = insert_board(sqlite_conn, slug="product", name="功能建议")
    bugs = insert_board(sqlite_conn, slug="bugs", name="问题反馈")
    now = datetime.now(UTC)

    insert_post(
        sqlite_conn,
        board_id=product,
        title="产品-open",
        created_at=now - timedelta(days=1),
        status="open",
    )
    insert_post(
        sqlite_conn,
        board_id=product,
        title="产品-planned",
        created_at=now - timedelta(days=1),
        status="planned",
    )
    insert_post(
        sqlite_conn,
        board_id=bugs,
        title="缺陷-open",
        created_at=now - timedelta(days=1),
        status="open",
    )

    filtered = (
        await client.get("/api/v1/admin/stats", params={"board": "product"})
    ).json()

    assert filtered["board"] == {"slug": "product", "name": "功能建议"}
    assert {item["status"]: item["count"] for item in filtered["status_breakdown"]} == {
        "open": 1,
        "planned": 1,
        "in_progress": 0,
        "completed": 0,
        "closed": 0,
    }
    # 五档依旧齐全、顺序不变。
    assert [item["status"] for item in filtered["status_breakdown"]] == list(
        STATUS_ORDER
    )

    unfiltered = (await client.get("/api/v1/admin/stats")).json()
    assert unfiltered["board"] is None
    # 「反馈口径」的四个块跟着筛：指标卡 + 趋势 + 状态分布。
    assert filtered["counts"]["posts"] == 2
    assert unfiltered["counts"]["posts"] == 3
    assert sum(point["count"] for point in filtered["series"]) == 2
    assert sum(point["count"] for point in unfiltered["series"]) == 3
    # 活跃用户 / 任务 / 看板分布仍是全站口径。
    for key in ("active_user_series", "top_users", "tasks", "board_breakdown"):
        assert filtered[key] == unfiltered[key]


async def test_unknown_board_falls_back_to_unfiltered(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    insert_post(
        sqlite_conn,
        board_id=board,
        title="唯一一条",
        created_at=datetime.now(UTC) - timedelta(days=1),
        status="open",
    )

    response = await client.get(
        "/api/v1/admin/stats", params={"board": "deleted-board"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["board"] is None
    assert {item["status"]: item["count"] for item in body["status_breakdown"]}[
        "open"
    ] == 1


async def test_board_filter_combines_with_window(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    insert_post(
        sqlite_conn,
        board_id=board,
        title="很久以前",
        created_at=datetime.now(UTC) - timedelta(days=60),
        status="open",
    )

    body = (
        await client.get("/api/v1/admin/stats", params={"board": "product", "days": 7})
    ).json()

    assert body["days"] == 7
    assert body["board"]["slug"] == "product"
    assert len(body["series"]) == 7
    # 状态分布是全量口径，不受 days 影响。
    assert {item["status"]: item["count"] for item in body["status_breakdown"]}[
        "open"
    ] == 1


async def test_board_view_cards_and_trend_match(
    client: AsyncClient, sqlite_conn
) -> None:
    """指标卡与趋势必须同源：选了看板后「近 7 天新增」也只数这个看板。"""
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    product = insert_board(sqlite_conn, slug="product", name="功能建议")
    bugs = insert_board(sqlite_conn, slug="bugs", name="问题反馈")
    now = datetime.now(UTC)

    insert_post(
        sqlite_conn,
        board_id=product,
        title="产品近三天",
        created_at=now - timedelta(days=2),
        status="open",
    )
    insert_post(
        sqlite_conn,
        board_id=product,
        title="产品已关闭",
        created_at=now - timedelta(days=40),
        status="closed",
    )
    insert_post(
        sqlite_conn,
        board_id=bugs,
        title="缺陷近一天",
        created_at=now - timedelta(days=1),
        status="open",
    )

    view = (await client.get("/api/v1/admin/stats", params={"board": "bugs"})).json()

    assert view["counts"] == {
        "posts": 1,
        "unclosed": 1,
        "closed": 0,
        "recent": 1,
        "active_users": 0,
        "active_anonymous": 0,
        "tasks_open": 0,
        "tasks_done": 0,
    }
    assert sum(point["count"] for point in view["series"]) == 1
    # 看板分布仍是全站：两个看板都在，数量是全站口径。
    assert {(item["slug"], item["count"]) for item in view["board_breakdown"]} == {
        ("product", 2),
        ("bugs", 1),
    }


async def test_active_users_split_into_top_others_and_anonymous(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    now = datetime.now(UTC)
    now_naive = now.replace(tzinfo=None)

    # 6 个登录用户：Top 5 之外的那个人应落进 other。
    actors = [
        insert_user(
            sqlite_conn, email=f"u{index}@example.com", display_name=f"U{index}"
        )
        for index in range(6)
    ]
    for index, user_id in enumerate(actors):
        post = insert_post(
            sqlite_conn,
            board_id=board,
            title=f"用户 {index} 的反馈",
            created_at=now,
            author_id=user_id,
        )
        # 让动作数拉开名次：第一个人多两条评论。
        if index == 0:
            for _ in range(2):
                insert_comment(
                    sqlite_conn,
                    post_id=post,
                    content={"type": "doc", "content": []},
                    author_id=user_id,
                )
    # 匿名只有「同一篇不能重复投票」的约束：换一篇再来一次才对。
    insert_vote(sqlite_conn, post_id=post, anonymous_token="anon-a", created_at=now)
    insert_vote(sqlite_conn, post_id=post, anonymous_token="anon-b", created_at=now)
    other_post = insert_post(
        sqlite_conn,
        board_id=board,
        title="另一篇",
        created_at=now,
    )
    insert_vote(
        sqlite_conn, post_id=other_post, anonymous_token="anon-a", created_at=now
    )

    body = (await client.get("/api/v1/admin/stats", params={"days": 7})).json()

    assert body["counts"]["active_users"] == 6
    assert body["counts"]["active_anonymous"] == 2

    # 动作都发生在 now，但「今天」要按自然日定位：本地时间刚过 0 点时
    # now - 2h 会掉进前一个 UTC 自然日，用 [-1] 取「今天」就不稳。
    today_key = now.date().isoformat()
    today = next(
        point["counts"]
        for point in body["active_user_series"]
        if point["date"] == today_key
    )
    top_ids = [user["user_id"] for user in body["top_users"]]
    assert len(top_ids) == 5
    for user_id in top_ids:
        assert today[f"u{user_id}"] == 1
    # 第 6 个人不在 Top 5 → 合并进 other；匿名按去重 token 计。
    assert today["other"] == 1
    assert today["anonymous"] == 2
    # 5 个 Top 5 各 1 + other 1 + 匿名 2 = 8（匿名去重后是 2 个设备）。
    assert sum(today.values()) == 8

    # 窗口外的活动不进来：60 天前的作者既不计入人数，也不出现在 any 序列里。
    old = insert_user(sqlite_conn, email="old@example.com", display_name="Old")
    insert_post(
        sqlite_conn,
        board_id=board,
        title="很久以前",
        created_at=now_naive - timedelta(days=60),
        author_id=old,
    )
    week = (await client.get("/api/v1/admin/stats", params={"days": 7})).json()
    assert week["counts"]["active_users"] == 6
    assert all(f"u{old}" not in point["counts"] for point in week["active_user_series"])


async def test_task_series_and_assignees(client: AsyncClient, sqlite_conn) -> None:
    insert_user(sqlite_conn, email=ADMIN_EMAIL, role="admin")
    await login(client, ADMIN_EMAIL)
    board = insert_board(sqlite_conn, slug="product", name="功能建议")
    now = datetime.now(UTC)
    now_naive = now.replace(tzinfo=None)
    doer = insert_user(sqlite_conn, email="doer@example.com", display_name="Doer")
    other = insert_user(sqlite_conn, email="other@example.com", display_name="Other")

    first = insert_post(
        sqlite_conn,
        board_id=board,
        title="任务一",
        created_at=now_naive - timedelta(days=3),
    )
    second = insert_post(
        sqlite_conn,
        board_id=board,
        title="任务二",
        created_at=now_naive - timedelta(days=2),
    )
    insert_task(
        sqlite_conn,
        post_id=first,
        assignee_id=doer,
        assignee_name="Doer",
        accepted_at=now_naive - timedelta(days=2),
        completed_at=now_naive - timedelta(days=1),
    )
    insert_task(
        sqlite_conn,
        post_id=second,
        assignee_id=other,
        assignee_name="Other",
        accepted_at=now_naive - timedelta(days=1),
    )

    body = (await client.get("/api/v1/admin/stats", params={"days": 7})).json()

    accepted = sum(point["accepted"] for point in body["task_series"])
    completed = sum(point["completed"] for point in body["task_series"])
    assert (accepted, completed) == (2, 1)
    assert len(body["task_series"]) == 7
    assert body["task_assignees"] == [
        {"name": "Doer", "open": 0, "done": 1},
        {"name": "Other", "open": 1, "done": 0},
    ]
    # 任务不随看板筛选。
    view = (
        await client.get("/api/v1/admin/stats", params={"days": 7, "board": "product"})
    ).json()
    assert view["task_series"] == body["task_series"]
    assert view["task_assignees"] == body["task_assignees"]
