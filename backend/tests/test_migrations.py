"""Alembic 初始迁移的 schema 契约测试。"""

from __future__ import annotations

import json
import sqlite3
import uuid

import pytest

from alembic import command
from tests.conftest import alembic_config

EXPECTED_TABLES = {
    "announcement_attachments",
    "announcements",
    "audit_logs",
    "boards",
    "changelog_attachments",
    "changelog_entries",
    "comments",
    "posts",
    "post_mentions",
    "post_tags",
    "post_tasks",
    "post_timeline_events",
    "rate_limit_counters",
    "tags",
    "uploads",
    "users",
    "votes",
}


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return {row[0] for row in rows} - {"alembic_version", "sqlite_sequence"}


def _index_sql(conn: sqlite3.Connection, name: str) -> str:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND name=?", (name,)
    ).fetchone()
    assert row is not None, f"index {name} missing"
    return row[0]


def _insert_board(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO boards (slug, name) VALUES ('general', 'General')")


def _insert_post(conn: sqlite3.Connection) -> str:
    post_id = uuid.uuid4().hex
    conn.execute(
        "INSERT INTO posts (id, board_id, title, content) VALUES (?, 1, 'hello', '{}')",
        (post_id,),
    )
    return post_id


def test_upgrade_creates_all_tables(sqlite_conn: sqlite3.Connection) -> None:
    assert _tables(sqlite_conn) == EXPECTED_TABLES

    version = sqlite_conn.execute("SELECT version_num FROM alembic_version").fetchone()
    assert version == ("0015_board_permissions_two_keys",)


def test_role_migration_resets_historical_admins(tmp_path) -> None:
    """上线时把历史 env 授予的 admin 行归零，管理员集合回到 ADMIN_EMAILS 派生。"""
    db_path = tmp_path / "role-reset.db"
    config = alembic_config(f"sqlite+aiosqlite:///{db_path.as_posix()}")
    command.upgrade(config, "0011_post_mentions")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO users (id, email, role) VALUES (1, 'stale@example.com', 'admin')"
        )
        conn.execute(
            "INSERT INTO users (id, email, role) VALUES (2, 'plain@example.com', 'user')"
        )
        conn.commit()
    finally:
        conn.close()

    command.upgrade(config, "head")

    conn = sqlite3.connect(db_path)
    try:
        roles = dict(conn.execute("SELECT email, role FROM users").fetchall())
    finally:
        conn.close()
    assert roles == {"stale@example.com": "user", "plain@example.com": "user"}


def test_vote_partial_unique_indexes(sqlite_conn: sqlite3.Connection) -> None:
    user_index = _index_sql(sqlite_conn, "uq_votes_post_user")
    anonymous_index = _index_sql(sqlite_conn, "uq_votes_post_anonymous")

    assert "UNIQUE" in user_index.upper()
    assert "WHERE user_id IS NOT NULL" in user_index
    assert "WHERE anonymous_token IS NOT NULL" in anonymous_index


def test_vote_duplicate_login_rejected(sqlite_conn: sqlite3.Connection) -> None:
    _insert_board(sqlite_conn)
    post_id = _insert_post(sqlite_conn)
    sqlite_conn.execute("INSERT INTO users (email) VALUES ('alice@example.com')")
    sqlite_conn.execute(
        "INSERT INTO votes (post_id, user_id) VALUES (?, 1)", (post_id,)
    )

    with pytest.raises(sqlite3.IntegrityError):
        sqlite_conn.execute(
            "INSERT INTO votes (post_id, user_id) VALUES (?, 1)", (post_id,)
        )

    # 同一用户不同 Post 可以投票。
    second_post = _insert_post(sqlite_conn)
    sqlite_conn.execute(
        "INSERT INTO votes (post_id, user_id) VALUES (?, 1)", (second_post,)
    )


def test_vote_duplicate_anonymous_rejected(sqlite_conn: sqlite3.Connection) -> None:
    _insert_board(sqlite_conn)
    post_id = _insert_post(sqlite_conn)
    sqlite_conn.execute(
        "INSERT INTO votes (post_id, anonymous_token) VALUES (?, 'anon-1')", (post_id,)
    )

    with pytest.raises(sqlite3.IntegrityError):
        sqlite_conn.execute(
            "INSERT INTO votes (post_id, anonymous_token) VALUES (?, 'anon-1')",
            (post_id,),
        )


def test_vote_allows_multiple_null_rows(sqlite_conn: sqlite3.Connection) -> None:
    """NULL 不参与部分唯一索引，避免匿名票互相覆盖。"""
    _insert_board(sqlite_conn)
    post_id = _insert_post(sqlite_conn)
    for token in ("anon-1", "anon-2", "anon-3"):
        sqlite_conn.execute(
            "INSERT INTO votes (post_id, anonymous_token) VALUES (?, ?)",
            (post_id, token),
        )


def test_post_status_check_constraint(sqlite_conn: sqlite3.Connection) -> None:
    _insert_board(sqlite_conn)
    post_id = _insert_post(sqlite_conn)

    with pytest.raises(sqlite3.IntegrityError):
        sqlite_conn.execute("UPDATE posts SET status='done' WHERE id=?", (post_id,))


def test_comment_content_migrates_to_rich_text(tmp_path) -> None:
    db_path = tmp_path / "comment-content.db"
    config = alembic_config(f"sqlite+aiosqlite:///{db_path.as_posix()}")
    command.upgrade(config, "0008_announcement_attachments")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("INSERT INTO boards (slug, name) VALUES ('general', 'General')")
        post_id = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO posts (id, board_id, title, content)"
            " VALUES (?, 1, 'hello', '{}')",
            (post_id,),
        )
        conn.execute(
            "INSERT INTO comments (id, post_id, content) VALUES (?, ?, ?)",
            (uuid.uuid4().hex, post_id, "旧评论"),
        )
        conn.commit()
    finally:
        conn.close()

    command.upgrade(config, "head")

    conn = sqlite3.connect(db_path)
    try:
        raw = conn.execute("SELECT content FROM comments").fetchone()[0]
    finally:
        conn.close()
    assert json.loads(raw) == {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "旧评论"}],
            }
        ],
    }


def test_timeline_backfills_created_event(tmp_path) -> None:
    db_path = tmp_path / "timeline-backfill.db"
    config = alembic_config(f"sqlite+aiosqlite:///{db_path.as_posix()}")
    command.upgrade(config, "0009_comment_rich_content")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO users (id, email, display_name) VALUES (1, 'alice@example.com', 'Alice')"
        )
        conn.execute("INSERT INTO boards (slug, name) VALUES ('general', 'General')")
        conn.execute(
            "INSERT INTO posts (id, board_id, title, content, author_id)"
            " VALUES (?, 1, 'hello', '{}', 1)",
            (uuid.uuid4().hex,),
        )
        conn.commit()
    finally:
        conn.close()

    command.upgrade(config, "head")

    conn = sqlite3.connect(db_path)
    try:
        event = conn.execute(
            "SELECT event_type, to_status, actor_id, actor_name"
            " FROM post_timeline_events"
        ).fetchone()
    finally:
        conn.close()
    assert event == ("created", "open", 1, "Alice")


def test_mentions_backfill_from_content(tmp_path) -> None:
    db_path = tmp_path / "mentions-backfill.db"
    config = alembic_config(f"sqlite+aiosqlite:///{db_path.as_posix()}")
    command.upgrade(config, "0010_post_timeline_tasks")

    mention = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "mention", "attrs": {"id": "2", "label": "Bob"}}],
            }
        ],
    }
    post_id = uuid.uuid4().hex
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO users (id, email, display_name) VALUES (1, 'a@example.com', 'A')"
        )
        conn.execute(
            "INSERT INTO users (id, email, display_name) VALUES (2, 'b@example.com', 'B')"
        )
        conn.execute("INSERT INTO boards (slug, name) VALUES ('general', 'General')")
        conn.execute(
            "INSERT INTO posts (id, board_id, title, content, author_id)"
            " VALUES (?, 1, 'hello', ?, 1)",
            (post_id, json.dumps(mention)),
        )
        conn.execute(
            "INSERT INTO comments (id, post_id, content) VALUES (?, ?, ?)",
            (uuid.uuid4().hex, post_id, json.dumps(mention)),
        )
        conn.commit()
    finally:
        conn.close()

    command.upgrade(config, "head")

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute("SELECT post_id, user_id FROM post_mentions").fetchall()
    finally:
        conn.close()
    # 正文与评论里的同一个人只投影一行
    assert rows == [(post_id, 2)]


def test_downgrade_removes_schema(tmp_path) -> None:
    db_path = tmp_path / "downgrade.db"
    config = alembic_config(f"sqlite+aiosqlite:///{db_path.as_posix()}")

    command.upgrade(config, "head")
    command.downgrade(config, "base")

    conn = sqlite3.connect(db_path)
    try:
        assert _tables(conn) == set()
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        assert version is None
    finally:
        conn.close()


def test_created_at_server_default_present(sqlite_conn: sqlite3.Connection) -> None:
    _insert_board(sqlite_conn)
    created_at = sqlite_conn.execute("SELECT created_at FROM boards").fetchone()[0]
    assert created_at is not None
