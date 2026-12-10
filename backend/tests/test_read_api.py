"""P1 读路径 API 契约测试：看板、反馈、更新日志与 keyset 分页。"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from httpx import AsyncClient

from tests.conftest import (
    insert_board,
    insert_changelog,
    insert_post,
    insert_user,
)

BASE = datetime(2026, 1, 1, 12, 0, 0)


# --------------------------------------------------------------------------- #
# 看板
# --------------------------------------------------------------------------- #


async def test_list_boards_with_counts(client: AsyncClient, sqlite_conn) -> None:
    product_id = insert_board(sqlite_conn, slug="product", name="功能建议")
    insert_board(sqlite_conn, slug="internal", name="内部看板")
    insert_post(sqlite_conn, board_id=product_id, title="a", created_at=BASE)
    insert_post(sqlite_conn, board_id=product_id, title="b", created_at=BASE)

    response = await client.get("/api/v1/boards")

    assert response.status_code == 200
    boards = response.json()
    # 已没有「非公开看板」概念，所有看板都在列表里。
    assert [board["slug"] for board in boards] == ["product", "internal"]
    assert boards[0]["post_count"] == 2
    assert boards[0]["created_at"].endswith("+00:00")
    assert boards[0]["permissions"] == {"view": "anonymous", "act": "anonymous"}


async def test_board_detail_unknown_returns_404(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn, slug="internal", name="内部看板")

    found = await client.get("/api/v1/boards/internal")
    missing = await client.get("/api/v1/boards/nope")

    assert found.status_code == 200
    assert missing.status_code == 404
    assert missing.json()["code"] == "BOARD_NOT_FOUND"


async def test_board_post_list_unknown_board_returns_404(client: AsyncClient) -> None:
    response = await client.get("/api/v1/boards/nope/posts")

    assert response.status_code == 404
    assert response.json()["code"] == "BOARD_NOT_FOUND"


# --------------------------------------------------------------------------- #
# 反馈列表与分页
# --------------------------------------------------------------------------- #


async def test_posts_keyset_pagination_has_no_gaps_or_duplicates(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    for index in range(25):
        insert_post(
            sqlite_conn,
            board_id=board_id,
            title=f"post-{index:02d}",
            created_at=BASE - timedelta(minutes=index),
            excerpt=f"第 {index} 条",
            vote_count=index,
        )

    titles: list[str] = []
    pages = 0
    cursor: str | None = None
    while True:
        params = {"limit": 10}
        if cursor:
            params["cursor"] = cursor
        response = await client.get("/api/v1/boards/product/posts", params=params)
        assert response.status_code == 200
        body = response.json()
        titles.extend(item["title"] for item in body["items"])
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break
        assert pages < 10, "分页未终止"

    assert pages == 3
    assert len(titles) == 25
    assert len(set(titles)) == 25
    assert titles == [f"post-{index:02d}" for index in range(25)]


async def test_posts_list_includes_author_and_anonymous(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    user_id = insert_user(sqlite_conn, email="lin@example.com", display_name="林小满")
    insert_post(
        sqlite_conn,
        board_id=board_id,
        title="登录用户",
        created_at=BASE,
        author_id=user_id,
    )
    insert_post(
        sqlite_conn,
        board_id=board_id,
        title="匿名用户",
        created_at=BASE - timedelta(minutes=1),
    )

    response = await client.get("/api/v1/boards/product/posts")
    items = response.json()["items"]

    assert items[0]["author_name"] == "林小满"
    assert items[1]["author_name"] is None


async def test_posts_list_rejects_invalid_cursor(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)

    response = await client.get(
        "/api/v1/boards/product/posts", params={"cursor": "not-a-cursor!!"}
    )

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_CURSOR"


# --------------------------------------------------------------------------- #
# 反馈详情
# --------------------------------------------------------------------------- #


async def test_post_detail_returns_rich_content(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    user_id = insert_user(sqlite_conn, email="lin@example.com", display_name="林小满")
    content = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "正文"}]},
            {"type": "video", "attrs": {"src": "uploads/demo.mp4", "poster": None}},
        ],
    }
    post_id = insert_post(
        sqlite_conn,
        board_id=board_id,
        title="带视频的反馈",
        created_at=BASE,
        content=content,
        author_id=user_id,
        vote_count=7,
        comment_count=2,
    )

    response = await client.get(f"/api/v1/posts/{post_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "带视频的反馈"
    assert body["board"] == {"id": board_id, "slug": "product", "name": "功能建议"}
    assert body["author_name"] == "林小满"
    assert body["content"] == content
    assert body["vote_count"] == 7
    assert body["comment_count"] == 2


async def test_post_detail_anonymous_has_no_author(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    post_id = insert_post(sqlite_conn, board_id=board_id, title="匿名", created_at=BASE)

    response = await client.get(f"/api/v1/posts/{post_id}")

    assert response.status_code == 200
    assert response.json()["author_name"] is None


async def test_post_neighbors_split_five_each_side(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    ids = [
        insert_post(
            sqlite_conn,
            board_id=board_id,
            title=f"t{i}",
            created_at=BASE + timedelta(hours=i),
        )
        for i in range(13)
    ]

    response = await client.get(f"/api/v1/posts/{ids[6]}/neighbors")

    assert response.status_code == 200
    body = response.json()
    assert [item["title"] for item in body["previous"]] == [
        "t1",
        "t2",
        "t3",
        "t4",
        "t5",
    ]
    assert [item["title"] for item in body["next"]] == ["t7", "t8", "t9", "t10", "t11"]
    assert body["next"][0]["id"] == str(uuid.UUID(ids[7]))


async def test_post_neighbors_fill_from_the_other_side(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    ids = [
        insert_post(
            sqlite_conn,
            board_id=board_id,
            title=f"t{i}",
            created_at=BASE + timedelta(hours=i),
        )
        for i in range(13)
    ]

    # 停在最早一条：前面没有，后面补齐到 2*limit = 10 条
    oldest = (await client.get(f"/api/v1/posts/{ids[0]}/neighbors")).json()
    # 停在倒数第二条：后面只有 1 条，前面补到 9 条
    second_last = (await client.get(f"/api/v1/posts/{ids[11]}/neighbors")).json()

    assert oldest["previous"] == []
    assert [item["title"] for item in oldest["next"]] == [f"t{i}" for i in range(1, 11)]

    assert len(second_last["previous"]) == 9
    assert [item["title"] for item in second_last["next"]] == ["t12"]
    assert [item["title"] for item in second_last["previous"]][0] == "t2"


async def test_post_neighbors_short_board_returns_both_sides(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    ids = [
        insert_post(
            sqlite_conn,
            board_id=board_id,
            title=f"t{i}",
            created_at=BASE + timedelta(hours=i),
        )
        for i in range(3)
    ]

    body = (await client.get(f"/api/v1/posts/{ids[1]}/neighbors")).json()

    assert [item["title"] for item in body["previous"]] == ["t0"]
    assert [item["title"] for item in body["next"]] == ["t2"]


async def test_post_neighbors_can_be_scoped_to_one_board(
    client: AsyncClient, sqlite_conn
) -> None:
    product = insert_board(sqlite_conn, slug="product", name="功能需求")
    bugs = insert_board(sqlite_conn, slug="bugs", name="问题反馈")
    current = insert_post(
        sqlite_conn,
        board_id=product,
        title="当前",
        created_at=BASE + timedelta(hours=5),
    )
    insert_post(sqlite_conn, board_id=product, title="同看板更早", created_at=BASE)
    insert_post(
        sqlite_conn,
        board_id=bugs,
        title="别的看板更早",
        created_at=BASE + timedelta(hours=1),
    )
    insert_post(
        sqlite_conn,
        board_id=bugs,
        title="别的看板更晚",
        created_at=BASE + timedelta(hours=9),
    )

    everything = (await client.get(f"/api/v1/posts/{current}/neighbors")).json()
    only_bugs = (
        await client.get(f"/api/v1/posts/{current}/neighbors?board=bugs")
    ).json()

    # 默认跨看板：两侧都算上，previous 按时间正序
    assert [item["title"] for item in everything["previous"]] == [
        "同看板更早",
        "别的看板更早",
    ]
    assert [item["title"] for item in everything["next"]] == ["别的看板更晚"]
    # 限定看板后只剩该看板的条目（「同看板更早」属于 product，被筛掉）
    assert [item["title"] for item in only_bugs["previous"]] == ["别的看板更早"]
    assert [item["title"] for item in only_bugs["next"]] == ["别的看板更晚"]


async def test_post_neighbors_unknown_post_returns_404(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn)
    response = await client.get(
        "/api/v1/posts/00000000-0000-4000-8000-000000000000/neighbors"
    )

    assert response.status_code == 404
    assert response.json()["code"] == "POST_NOT_FOUND"


async def test_post_detail_lists_referenced_posts_in_content_order(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    other_board = insert_board(sqlite_conn, slug="internal", name="内部")
    kept_id = insert_post(
        sqlite_conn, board_id=board_id, title="旧标题", created_at=BASE
    )
    other_id = insert_post(
        sqlite_conn, board_id=other_board, title="另一看板", created_at=BASE
    )

    def ref(post_id: str, title: str) -> dict:
        return {
            "type": "postRef",
            "attrs": {"id": str(uuid.UUID(post_id)), "title": title},
        }

    content = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [ref(other_id, "另一看板")]},
            {"type": "paragraph", "content": [ref(kept_id, "旧标题")]},
            {"type": "paragraph", "content": [ref(kept_id, "旧标题")]},
            {
                "type": "paragraph",
                "content": [
                    ref("00000000-0000-4000-8000-000000000000", "已被删除的反馈")
                ],
            },
        ],
    }
    post_id = insert_post(
        sqlite_conn,
        board_id=board_id,
        title="引用其他反馈",
        created_at=BASE,
        content=content,
    )

    response = await client.get(f"/api/v1/posts/{post_id}")

    assert response.status_code == 200
    # 只留仍存在的，去重，标题取库里最新值
    assert response.json()["references"] == [
        {"id": str(uuid.UUID(other_id)), "title": "另一看板"},
        {"id": str(uuid.UUID(kept_id)), "title": "旧标题"},
    ]


async def test_post_detail_unknown_returns_404(client: AsyncClient) -> None:
    response = await client.get("/api/v1/posts/00000000-0000-4000-8000-000000000000")

    assert response.status_code == 404
    assert response.json()["code"] == "POST_NOT_FOUND"


async def test_post_in_any_board_is_readable(client: AsyncClient, sqlite_conn) -> None:
    board_id = insert_board(sqlite_conn, slug="internal", name="内部")
    post_id = insert_post(sqlite_conn, board_id=board_id, title="机密", created_at=BASE)

    response = await client.get(f"/api/v1/posts/{post_id}")

    assert response.status_code == 200
    assert response.json()["title"] == "机密"


# --------------------------------------------------------------------------- #
# 更新日志
# --------------------------------------------------------------------------- #


async def test_changelog_list_hides_drafts(client: AsyncClient, sqlite_conn) -> None:
    insert_changelog(sqlite_conn, title="已发布", created_at=BASE)
    insert_changelog(
        sqlite_conn, title="草稿", created_at=BASE - timedelta(hours=1), published=False
    )

    response = await client.get("/api/v1/changelogs")
    assert response.status_code == 200
    assert [item["title"] for item in response.json()["items"]] == ["已发布"]

    # P1 尚无鉴权，include_drafts 对匿名请求不生效。
    drafts = await client.get("/api/v1/changelogs", params={"include_drafts": "true"})
    assert [item["title"] for item in drafts.json()["items"]] == ["已发布"]


async def test_changelog_detail_draft_returns_404(
    client: AsyncClient, sqlite_conn
) -> None:
    entry_id = insert_changelog(
        sqlite_conn, title="草稿", created_at=BASE, published=False
    )

    response = await client.get(f"/api/v1/changelogs/{entry_id}")

    assert response.status_code == 404
    assert response.json()["code"] == "CHANGELOG_NOT_FOUND"


async def test_changelog_detail_returns_content(
    client: AsyncClient, sqlite_conn
) -> None:
    content = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "发布说明"}]}
        ],
    }
    entry_id = insert_changelog(
        sqlite_conn, title="v1.0", created_at=BASE, content=content
    )

    response = await client.get(f"/api/v1/changelogs/{entry_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["content"] == content
    assert body["published_at"].endswith("+00:00")


async def test_changelog_list_keyset_pagination(
    client: AsyncClient, sqlite_conn
) -> None:
    for index in range(3):
        insert_changelog(
            sqlite_conn,
            title=f"entry-{index}",
            created_at=BASE - timedelta(days=index),
            published=True,
        )

    first = await client.get("/api/v1/changelogs", params={"limit": 2})
    body = first.json()
    assert [item["title"] for item in body["items"]] == ["entry-0", "entry-1"]
    assert body["next_cursor"]

    second = await client.get(
        "/api/v1/changelogs",
        params={"limit": 2, "cursor": body["next_cursor"]},
    )
    assert [item["title"] for item in second.json()["items"]] == ["entry-2"]
    assert second.json()["next_cursor"] is None
