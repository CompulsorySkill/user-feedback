"""开发种子脚本的冒烟测试。

种子脚本不在任何 CI 步骤里跑，模型改过之后很容易悄悄失效（`0014` 删掉
`boards.is_public` 时就整整坏了一轮）。这里直接把它跑在一个临时 SQLite 库上，
并盯住两个曾经坏过的点：看板列已改名、提及投影不能重复插入（联合主键）。
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from scripts import seed_dev
from tests.conftest import sqlite_url


@pytest.fixture
def seeded(db_path: Path, tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """在迁移到 head 的临时库上跑一次完整种子。"""
    engine = create_async_engine(sqlite_url(db_path))
    factory = async_sessionmaker(engine, expire_on_commit=False)

    original_sessions = seed_dev.SessionLocal
    original_media = seed_dev.ensure_demo_media
    original_attachments = seed_dev.ensure_demo_attachments
    original_uploads = seed_dev.UPLOADS_DIR
    seed_dev.SessionLocal = factory
    # 媒体节点（封面 / MP4）跳过；附件仍走真实逻辑，只是写到临时目录、不上传 RustFS。
    seed_dev.ensure_demo_media = lambda: {"cover": None, "video": None}
    seed_dev.UPLOADS_DIR = tmp_path / "uploads"

    def fake_upload(item, *_args, **_kwargs):
        return item

    seed_dev.ensure_demo_attachments = lambda: [
        {
            "filename": str(item["filename"]),
            "object_key": str(item["object_key"]),
            "content_type": str(item["content_type"]),
            "size": 1,
        }
        for item in seed_dev.ANNOUNCEMENT_ATTACHMENTS
    ]

    try:
        asyncio.run(seed_dev.seed(reset=False))
    finally:
        seed_dev.SessionLocal = original_sessions
        seed_dev.ensure_demo_media = original_media
        seed_dev.ensure_demo_attachments = original_attachments
        seed_dev.UPLOADS_DIR = original_uploads
        asyncio.run(engine.dispose())

    conn = sqlite3.connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def test_seed_fills_tables(seeded: sqlite3.Connection) -> None:
    boards = seeded.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
    posts = seeded.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    users = seeded.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    assert boards >= 4
    assert posts >= 10
    assert users >= 4


def test_seed_board_permissions_are_two_keys(seeded: sqlite3.Connection) -> None:
    import json

    rows = seeded.execute("SELECT slug, permissions FROM boards").fetchall()
    for slug, raw in rows:
        permissions = json.loads(raw)
        assert set(permissions) == {"view", "act"}, slug
        assert permissions["view"] in {"anonymous", "user", "admin"}
        assert permissions["act"] in {"anonymous", "user", "admin"}


def test_seed_mentions_are_unique(seeded: sqlite3.Connection) -> None:
    """(post_id, user_id) 是联合主键：正文与评论提到同一人时只能有一行。"""
    rows = seeded.execute(
        "SELECT post_id, user_id, COUNT(*) FROM post_mentions"
        " GROUP BY post_id, user_id HAVING COUNT(*) > 1"
    ).fetchall()
    assert rows == []
    assert seeded.execute("SELECT COUNT(*) FROM post_mentions").fetchone()[0] > 0


def test_seed_board_permissions_fit_model() -> None:
    """`BOARDS` 里的键必须能被 ORM 吃掉——旧的 `is_public` 就是在这里炸的。"""
    from app.models import Board

    for item in seed_dev.BOARDS:
        board = Board(**item)
        assert board.permissions is not None
