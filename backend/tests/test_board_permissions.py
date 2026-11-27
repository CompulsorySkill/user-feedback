"""看板权限：每能力一个最低角色阈值，管理员恒可。"""

from __future__ import annotations

import itertools
import time
from datetime import datetime

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.models.board import BOARD_CAPABILITIES, BOARD_ROLES, Board
from app.services.board_access import board_allows, identity_role, role_allows
from tests.conftest import TEST_SSO_SECRET, insert_board, insert_post

SSO_SECRET = TEST_SSO_SECRET
ADMIN_EMAIL = "admin@example.com"
BASE = datetime(2026, 3, 1, 12, 0, 0)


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


def board_with(permissions: dict[str, str]) -> Board:
    board = Board(slug="product", name="功能建议")
    board.permissions = {
        "post": "anonymous",
        "vote": "anonymous",
        "comment": "anonymous",
        **permissions,
    }
    return board


# --------------------------------------------------------------------------- #
# 阶梯是结构性的：匿名能做 ⇒ 登录用户能做 ⇒ 管理员能做
# --------------------------------------------------------------------------- #


def test_role_ladder_is_monotone_for_every_combination() -> None:
    for values in itertools.product(BOARD_ROLES, repeat=len(BOARD_CAPABILITIES)):
        board = board_with(dict(zip(BOARD_CAPABILITIES, values, strict=True)))
        for capability in BOARD_CAPABILITIES:
            anonymous = role_allows(board, capability, "anonymous")
            user = role_allows(board, capability, "user")
            admin = role_allows(board, capability, "admin")
            assert user or not anonymous, values
            assert admin or not user, values
            # 管理员恒可：没有任何阈值能把管理员挡在外面。
            assert admin, values


def test_unrecognized_visitor_counts_as_anonymous() -> None:
    """没 cookie 的访客写操作会先拿到匿名身份，所以先按 anonymous 计。"""
    board = board_with({})
    for capability in BOARD_CAPABILITIES:
        assert role_allows(board, capability, None) is False
        assert identity_role(None) == "anonymous"
        assert board_allows(board, capability, None) is True


def test_missing_key_falls_back_to_anonymous() -> None:
    board = Board(slug="product", name="功能建议")
    board.permissions = {"post": "user"}
    assert role_allows(board, "vote", "anonymous") is True


# --------------------------------------------------------------------------- #
# 接口行为
# --------------------------------------------------------------------------- #


async def test_board_response_exposes_capability_bits(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn, permissions={"post": "user", "comment": "admin"})

    anonymous = await client.get("/api/v1/boards/product")

    assert anonymous.status_code == 200, anonymous.text
    body = anonymous.json()
    assert body["permissions"] == {
        "post": "user",
        "vote": "anonymous",
        "comment": "admin",
    }
    assert body["can_post"] is False
    assert body["can_vote"] is True
    assert body["can_comment"] is False

    await login(client, "alice@example.com", name="Alice")
    as_user = (await client.get("/api/v1/boards/product")).json()
    assert as_user["can_post"] is True
    assert as_user["can_comment"] is False

    await login(client, ADMIN_EMAIL, name="管理员")
    as_admin = (await client.get("/api/v1/boards/product")).json()
    assert as_admin["can_post"] is True
    assert as_admin["can_vote"] is True
    assert as_admin["can_comment"] is True


async def test_user_threshold_blocks_anonymous_posting(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn, permissions={"post": "user"})

    blocked = await client.post(
        "/api/v1/boards/product/posts", json={"title": "匿名", "content": doc()}
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "ANONYMOUS_POSTING_DISABLED"

    await login(client, "alice@example.com", name="Alice")
    allowed = await client.post(
        "/api/v1/boards/product/posts", json={"title": "登录", "content": doc()}
    )
    assert allowed.status_code == 201, allowed.text


async def test_admin_threshold_blocks_logged_in_user(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn, permissions={"post": "admin"})

    await login(client, "alice@example.com", name="Alice")
    blocked = await client.post(
        "/api/v1/boards/product/posts", json={"title": "普通用户", "content": doc()}
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "USER_POSTING_DISABLED"

    await login(client, ADMIN_EMAIL, name="管理员")
    allowed = await client.post(
        "/api/v1/boards/product/posts", json={"title": "管理员", "content": doc()}
    )
    assert allowed.status_code == 201, allowed.text


async def test_user_threshold_blocks_anonymous_vote_and_comment(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(
        sqlite_conn, permissions={"vote": "user", "comment": "user"}
    )
    post_id = insert_post(
        sqlite_conn,
        board_id=board_id,
        title="仅登录",
        created_at=BASE,
    )

    vote = await client.post(f"/api/v1/posts/{post_id}/vote")
    assert vote.status_code == 403
    assert vote.json()["code"] == "ANONYMOUS_VOTING_DISABLED"

    comment = await client.post(
        f"/api/v1/posts/{post_id}/comments", json={"content": doc("评论")}
    )
    assert comment.status_code == 403
    assert comment.json()["code"] == "ANONYMOUS_COMMENTING_DISABLED"

    detail = (await client.get(f"/api/v1/posts/{post_id}")).json()
    assert detail["can_vote"] is False
    assert detail["can_comment"] is False

    await login(client, "alice@example.com", name="Alice")
    detail = (await client.get(f"/api/v1/posts/{post_id}")).json()
    assert detail["can_vote"] is True
    assert detail["can_comment"] is True
    assert (await client.post(f"/api/v1/posts/{post_id}/vote")).status_code == 200
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments", json={"content": doc("评论")}
        )
    ).status_code == 201


async def test_admin_threshold_blocks_logged_in_user_vote(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn, permissions={"vote": "admin"})
    post_id = insert_post(
        sqlite_conn, board_id=board_id, title="仅管理员", created_at=BASE
    )

    await login(client, "alice@example.com", name="Alice")
    blocked = await client.post(f"/api/v1/posts/{post_id}/vote")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "USER_VOTING_DISABLED"

    await login(client, ADMIN_EMAIL, name="管理员")
    assert (await client.post(f"/api/v1/posts/{post_id}/vote")).status_code == 200


async def test_admin_board_update_merges_permissions(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn, permissions={"post": "user"})
    await login(client, ADMIN_EMAIL, name="管理员")

    response = await client.patch(
        f"/api/v1/admin/boards/{board_id}", json={"permissions": {"comment": "admin"}}
    )

    assert response.status_code == 200, response.text
    assert response.json()["permissions"] == {
        "post": "user",
        "vote": "anonymous",
        "comment": "admin",
    }


async def test_admin_board_update_rejects_unknown_role(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    await login(client, ADMIN_EMAIL, name="管理员")

    response = await client.patch(
        f"/api/v1/admin/boards/{board_id}", json={"permissions": {"post": "guest"}}
    )

    assert response.status_code == 422, response.text
