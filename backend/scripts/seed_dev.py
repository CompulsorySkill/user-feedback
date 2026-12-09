"""开发种子数据：看板、反馈、评论、更新日志、公告，以及本地演示媒体。

用法（在 backend/ 下执行）::

    uv run python -m scripts.seed_dev
    uv run python -m scripts.seed_dev --reset

媒体文件写入 ``backend/.dev-storage/``（已 gitignore），并上传到本机 RustFS 的
``storage`` bucket；前端经 Vite ``/storage`` 代理读取，生产环境由 Caddy 反代，
路径语义一致。公告附件同样写入 ``.dev-storage/uploads/`` 并上传，供下载接口验证。
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select

from app.core.db import SessionLocal, engine
from app.models import (
    Announcement,
    AnnouncementAttachment,
    Board,
    ChangelogEntry,
    Comment,
    Post,
    PostMention,
    PostRequirement,
    PostTag,
    PostTimelineEvent,
    Requirement,
    RequirementAssignee,
    Tag,
    Upload,
    User,
)
from app.models.post import status_for
from app.services.rich_text import mentioned_user_ids
from scripts import bootstrap_storage

BACKEND_DIR = Path(__file__).resolve().parents[1]
STORAGE_DIR = BACKEND_DIR / ".dev-storage"
UPLOADS_DIR = STORAGE_DIR / "uploads"

NOW = datetime.now(UTC).replace(tzinfo=None)

BUILTIN_TAGS = ("体验", "性能", "A模块", "B模块", "C模块")
POST_TAGS = {
    "product": ["体验", "A模块"],
    "bugs": ["性能", "B模块"],
    "improvements": ["体验", "C模块"],
}


# --------------------------------------------------------------------------- #
# Tiptap JSON 构造
# --------------------------------------------------------------------------- #


def doc(*nodes: dict[str, Any]) -> dict[str, Any]:
    return {"type": "doc", "content": list(nodes)}


def paragraph(text: str, **marks: bool) -> dict[str, Any]:
    node: dict[str, Any] = {"type": "paragraph", "content": [text_node(text, **marks)]}
    return node


def text_node(text: str, *, bold: bool = False, code: bool = False) -> dict[str, Any]:
    marks: list[dict[str, str]] = []
    if bold:
        marks.append({"type": "bold"})
    if code:
        marks.append({"type": "code"})
    node: dict[str, Any] = {"type": "text", "text": text}
    if marks:
        node["marks"] = marks
    return node


def heading(level: int, text: str) -> dict[str, Any]:
    return {
        "type": "heading",
        "attrs": {"level": level},
        "content": [text_node(text)],
    }


def bullet_list(items: list[str]) -> dict[str, Any]:
    return {
        "type": "bulletList",
        "content": [
            {"type": "listItem", "content": [paragraph(item)]} for item in items
        ],
    }


def ordered_list(items: list[str]) -> dict[str, Any]:
    return {
        "type": "orderedList",
        "attrs": {"start": 1},
        "content": [
            {"type": "listItem", "content": [paragraph(item)]} for item in items
        ],
    }


def blockquote(text: str) -> dict[str, Any]:
    return {"type": "blockquote", "content": [paragraph(text)]}


def mention_node(label: str) -> dict[str, Any]:
    return {"type": "mention", "attrs": {"id": f"seed-{label}", "label": label}}


def bind_mentions(node: Any, user_ids: dict[str, int]) -> None:
    """种子里的 mention 先用 label 占位，写入前替换成真实用户 id。"""
    if not isinstance(node, dict):
        return
    if node.get("type") == "mention":
        attrs = node.setdefault("attrs", {})
        label = attrs.get("label")
        if label in user_ids:
            attrs["id"] = str(user_ids[label])
    for child in node.get("content") or []:
        bind_mentions(child, user_ids)


def paragraph_nodes(*nodes: dict[str, Any]) -> dict[str, Any]:
    return {"type": "paragraph", "content": list(nodes)}


def code_block(text: str) -> dict[str, Any]:
    return {
        "type": "codeBlock",
        "attrs": {"language": "bash"},
        "content": [text_node(text)],
    }


def image_node(src: str, alt: str, title: str | None = None) -> dict[str, Any]:
    return {"type": "image", "attrs": {"src": src, "alt": alt, "title": title}}


def video_node(src: str, poster: str | None = None) -> dict[str, Any]:
    return {"type": "video", "attrs": {"src": src, "poster": poster}}


# --------------------------------------------------------------------------- #
# 演示媒体
# --------------------------------------------------------------------------- #


def ensure_demo_media() -> dict[str, str | None]:
    """生成演示封面与 MP4 并上传到本机 RustFS；失败则跳过媒体节点。"""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    cover = UPLOADS_DIR / "demo-cover.png"
    video = UPLOADS_DIR / "demo.mp4"

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        if not cover.exists():
            subprocess.run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "gradients=s=1200x630:c0=0x4f46e5:c1=0x8b5cf6:d=1",
                    "-frames:v",
                    "1",
                    str(cover),
                ],
                check=False,
            )
        if not video.exists():
            subprocess.run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=s=640x360:d=3",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(video),
                ],
                check=False,
            )

    if not cover.exists() and not video.exists():
        return {"cover": None, "video": None}

    try:
        client = bootstrap_storage.build_client()
        bootstrap_storage.ensure_bucket(client)
        if cover.exists():
            bootstrap_storage.upload_file(
                client, cover, "uploads/demo-cover.png", "image/png"
            )
        if video.exists():
            bootstrap_storage.upload_file(
                client, video, "uploads/demo.mp4", "video/mp4"
            )
    except Exception as exc:  # noqa: BLE001 - RustFS 未启动时降级为无媒体
        print(f"RustFS 不可用，跳过演示媒体上传：{exc}")
        return {"cover": None, "video": None}

    return {
        "cover": "uploads/demo-cover.png" if cover.exists() else None,
        "video": "uploads/demo.mp4" if video.exists() else None,
    }


ANNOUNCEMENT_ATTACHMENTS = [
    {
        "filename": "公告附件示例.md",
        "object_key": "uploads/seed-announcement-sample.md",
        "content_type": "text/markdown",
        "body": (
            "# 公告附件示例\n\n"
            "这是开发种子数据生成的公告附件，用于验证下载接口。\n\n"
            "- 下载时强制 Content-Disposition: attachment\n"
            "- 公开公告的附件无需登录即可下载\n"
        ),
    },
    {
        "filename": "维护窗口说明.txt",
        "object_key": "uploads/seed-announcement-maintenance.txt",
        "content_type": "text/plain",
        "body": "维护窗口：每周三 02:00-03:00（UTC+8）\n期间反馈系统只读。\n",
    },
]


def ensure_demo_attachments() -> list[dict[str, str | int]]:
    """生成公告附件并上传 RustFS；不可用时返回空列表，跳过附件行。"""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []
    for item in ANNOUNCEMENT_ATTACHMENTS:
        path = UPLOADS_DIR / str(item["filename"])
        if not path.exists():
            path.write_text(str(item["body"]), encoding="utf-8")
        files.append({**item, "path": path, "size": path.stat().st_size})

    try:
        client = bootstrap_storage.build_client()
        bootstrap_storage.ensure_bucket(client)
        for item in files:
            bootstrap_storage.upload_file(
                client,
                item["path"],
                str(item["object_key"]),
                str(item["content_type"]),
            )
    except Exception as exc:  # noqa: BLE001 - RustFS 未启动时降级为无附件
        print(f"RustFS 不可用，跳过公告附件上传：{exc}")
        return []

    return [
        {
            "filename": item["filename"],
            "object_key": item["object_key"],
            "content_type": item["content_type"],
            "size": item["size"],
        }
        for item in files
    ]


# --------------------------------------------------------------------------- #
# 种子数据定义
# --------------------------------------------------------------------------- #

BOARDS = [
    {
        "slug": "product",
        "name": "功能需求",
        "description": "希望新增或改进的能力。公开投票、公开跟进，管理员会同步状态。",
        "permissions": {"view": "anonymous", "act": "anonymous"},
    },
    {
        "slug": "bugs",
        "name": "问题反馈",
        "description": "使用中遇到的异常与缺陷，修复进展会在这里更新。",
        "permissions": {"view": "anonymous", "act": "anonymous"},
    },
    {
        "slug": "improvements",
        "name": "改进建议",
        "description": "产品、流程与协作方式的改进想法。",
        "permissions": {"view": "anonymous", "act": "anonymous"},
    },
    {
        "slug": "internal",
        "name": "内部看板",
        "description": "仅管理员可见，用于验证看板可见性（view 阈值）。",
        "permissions": {"view": "admin", "act": "admin"},
    },
]

USERS = [
    {"email": "linxiaoman@example.com", "display_name": "林小满", "role": "admin"},
    {"email": "chenyi@example.com", "display_name": "陈亦", "role": "user"},
    {"email": "shenzhiyuan@example.com", "display_name": "沈知远", "role": "user"},
    {"email": "zhouyuan@example.com", "display_name": "周予安", "role": "admin"},
]

# 需求项演示数据：覆盖三态、三档优先级、无关联 / 多条关联、私有项（公开路线图不该出现）。
# hours = (created_hours_ago, started_hours_ago, completed_hours_ago)，None 表示未经历该阶段。
REQUIREMENTS: list[dict[str, Any]] = [
    {
        "title": "支持按标签筛选反馈",
        "status": "planned",
        "priority": "high",
        "is_public": True,
        "lead": "标签已经能打了，但列表还不能按标签组合筛选，希望补上多选筛选。",
        "hours": (30, None, None),
        "assignees": [1],
        "posts": [0],
    },
    {
        "title": "评论支持 Markdown 快捷输入",
        "status": "planned",
        "priority": "medium",
        "is_public": True,
        "lead": "写评论时希望直接敲 **加粗** 和 `代码`，不用点工具栏。",
        "hours": (52, None, None),
        "assignees": [],
        "posts": [],
    },
    {
        "title": "反馈详情页显示相关需求项",
        "status": "started",
        "priority": "medium",
        "is_public": True,
        "lead": "让提反馈的人一眼看到这件事已经进了路线图，减少重复反馈。",
        "hours": (72, 20, None),
        "assignees": [0, 3],
        "posts": [],
    },
    {
        "title": "站内信通知被采纳的反馈",
        "status": "started",
        "priority": "high",
        "is_public": True,
        "lead": "反馈进入路线图或上线时，通过站内信告知作者，不再依赖邮件。",
        "hours": (96, 40, None),
        "assignees": [1],
        "posts": [],
    },
    {
        "title": "搜索支持拼音匹配",
        "status": "completed",
        "priority": "medium",
        "is_public": True,
        "lead": "输入 pinfen 也能搜到「评分」，减少输入法切换成本。",
        "hours": (240, 200, 32),
        "assignees": [2],
        "posts": [],
    },
    {
        "title": "公告支持定时发布",
        "status": "completed",
        "priority": "low",
        "is_public": True,
        "lead": "维护预告希望提前写好后到点自动发布。",
        "hours": (300, 260, 120),
        "assignees": [0],
        "posts": [],
    },
    {
        "title": "移动端适配评估",
        "status": "planned",
        "priority": "low",
        "is_public": False,
        "lead": "内部讨论项：先评估成本，不承诺排期。",
        "hours": (18, None, None),
        "assignees": [],
        "posts": [],
    },
]

# (board_slug, title, category, author_index|None, votes, comments, hours_ago, 简介, 富文本节点)
POSTS: list[dict[str, Any]] = [
    {
        "board": "product",
        "title": "希望支持按标签筛选反馈",
        "category": None,
        "author": 0,
        "votes": 42,
        "comments": 6,
        "hours_ago": 3,
        "lead": "反馈多了以后很难快速定位，希望看板能给每条反馈打标签，并支持组合筛选。",
        "body": [
            heading(2, "使用场景"),
            paragraph(
                "团队每周整理反馈时，需要在「功能需求」和「体验问题」之间来回切换，如果有标签就能一次筛完。"
            ),
            bullet_list(
                [
                    "标签由管理员维护，普通用户只能选择",
                    "支持多选筛选，筛选条件写入 URL 便于分享",
                    "列表项展示标签，最多两行",
                ]
            ),
            blockquote("如果标签能力太重，先支持单标签也可以接受。"),
        ],
    },
    {
        "board": "bugs",
        "title": "移动端上传图片时偶发失败",
        "category": "started",
        "author": 1,
        "votes": 28,
        "comments": 9,
        "hours_ago": 8,
        "lead": "在 iOS Safari 上从相册选择大图后，上传进度会停在 99%，刷新后图片丢失。",
        "body": [
            heading(2, "复现步骤"),
            ordered_list(
                [
                    "iPhone 15 / iOS 18，Safari 打开反馈详情",
                    "点击插入图片，从相册选择一张 HEIC 原图",
                    "等待上传，进度停在 99% 约 30 秒后失败",
                ]
            ),
            paragraph(
                "同一张图片在桌面端 Chrome 上传正常，怀疑与移动端内存或超时有关。"
            ),
            code_block(
                "POST /api/v1/uploads/presign -> 200\nPUT /storage/uploads/... -> net::ERR_CONNECTION_RESET"
            ),
        ],
    },
    {
        "board": "product",
        "title": "增加反馈的导出能力（CSV / Markdown）",
        "category": "started",
        "author": 2,
        "votes": 23,
        "comments": 3,
        "hours_ago": 26,
        "lead": "希望管理员可以把一个看板的反馈导出，用于季度复盘和归档。",
        "body": [
            paragraph(
                "导出内容建议包含标题、状态、投票数、评论数与创建时间，Markdown 版本保留富文本结构。"
            ),
            paragraph_nodes(
                text_node("字段想先对齐一下，"),
                mention_node("林小满"),
                text_node(" 和 "),
                mention_node("周予安"),
                text_node(" 有空时帮忙看看。"),
            ),
            bullet_list(
                ["CSV：一行一条，便于表哥分析", "Markdown：保留标题层级与列表"]
            ),
        ],
    },
    {
        "board": "product",
        "title": "更新日志支持定时发布",
        "category": "completed",
        "author": 0,
        "votes": 19,
        "comments": 4,
        "hours_ago": 50,
        "lead": "发版时间和写日志的时间经常对不上，希望能预约发布时间。",
        "body": [
            paragraph("已上线：创建更新日志时可填写发布时间，到点自动转为已发布。"),
            paragraph_nodes(
                text_node("排期时和 "),
                mention_node("周予安"),
                text_node(" 对过，发布流程已验收。"),
            ),
            paragraph("实现上只增加了一个 scheduled_at 字段，未引入额外队列。"),
        ],
    },
    {
        "board": "product",
        "title": "匿名用户绑定邮箱后保留历史",
        "category": None,
        "author": None,
        "votes": 17,
        "comments": 2,
        "hours_ago": 74,
        "lead": "匿名发的反馈在登录后就找不到了，希望登录时能自动合并。",
        "body": [
            paragraph(
                "匿名身份通过 HttpOnly cookie 识别，登录时应把历史反馈和投票归到账号下。"
            ),
            paragraph("注意：匿名 cookie 不作为授权依据，合并只发生在登录瞬间。"),
        ],
    },
    {
        "board": "product",
        "title": "评论支持 Markdown 快捷输入",
        "category": None,
        "author": 1,
        "votes": 15,
        "comments": 5,
        "hours_ago": 96,
        "lead": "评论里写代码片段很难看，希望能用反引号包住代码。",
        "body": [
            paragraph(
                "只需要支持行内代码、代码块、加粗与列表即可，不需要完整 Markdown。"
            ),
            bullet_list(["`code` 行内代码", "``` 代码块 ```", "**加粗**"]),
        ],
    },
    {
        "board": "product",
        "title": "看板支持自定义排序",
        "category": None,
        "author": 2,
        "votes": 12,
        "comments": 1,
        "hours_ago": 120,
        "lead": "希望可以按投票数、最新、最近更新排序，而不是固定按时间。",
        "body": [paragraph("排序参数通过查询字符串传递，默认按最新。")],
    },
    {
        "board": "bugs",
        "title": "反馈详情页首次加载较慢",
        "category": "planned",
        "author": None,
        "votes": 11,
        "comments": 7,
        "hours_ago": 140,
        "lead": "冷启动时详情页要等 2 秒以上，列表页却很快。",
        "body": [
            paragraph("初步排查是详情接口同时查询了看板与作者信息，缺少组合索引。"),
            code_block("EXPLAIN QUERY PLAN SELECT * FROM posts WHERE id = ?"),
        ],
    },
    {
        "board": "product",
        "title": "支持把反馈标记为「重复」",
        "category": "not_planned",
        "author": 0,
        "votes": 9,
        "comments": 2,
        "hours_ago": 168,
        "lead": "重复反馈会分散投票，希望能合并到主反馈并保留跳转。",
        "body": [paragraph("该需求已合并到「反馈去重与合并」议题，先关闭本贴。")],
    },
    {
        "board": "product",
        "title": "增加深色模式跟随系统",
        "category": "completed",
        "author": 1,
        "votes": 31,
        "comments": 8,
        "hours_ago": 190,
        "lead": "夜里看反馈太刺眼，希望能跟随系统切换深色模式。",
        "body": [
            paragraph("已上线：默认跟随系统 prefers-color-scheme，不提供手动切换。"),
        ],
    },
    {
        "board": "product",
        "title": "希望提供 API Token 供内部系统写入",
        "category": None,
        "author": 2,
        "votes": 8,
        "comments": 3,
        "hours_ago": 210,
        "lead": "客服系统想自动把工单同步成反馈，需要长期有效的调用凭证。",
        "body": [
            paragraph("Token 需要能限定看板与权限范围，并支持随时吊销。"),
            blockquote("首期可以只读，写入留到后续版本。"),
        ],
    },
    {
        "board": "product",
        "title": "富文本粘贴图片直接上传",
        "category": "started",
        "author": None,
        "votes": 26,
        "comments": 4,
        "hours_ago": 240,
        "lead": "截图后直接粘贴到编辑器，希望自动上传而不是插入本地路径。",
        "body": [
            paragraph("当前粘贴图片只会插入本地 blob，刷新后图片就没了。"),
            paragraph("预期行为：粘贴后先占位，上传成功再替换为 object key。"),
        ],
    },
    {
        "board": "bugs",
        "title": "投票后无法取消",
        "category": "completed",
        "author": 0,
        "votes": 21,
        "comments": 5,
        "hours_ago": 300,
        "lead": "误点投票后没有撤销入口，希望再次点击可以取消。",
        "body": [paragraph("已修复：再次点击投票按钮会取消并回滚计数。")],
    },
    {
        "board": "bugs",
        "title": "视频在部分安卓机型无法播放",
        "category": None,
        "author": 1,
        "votes": 14,
        "comments": 6,
        "hours_ago": 330,
        "lead": "部分安卓机点击播放后一直转圈，桌面端正常。",
        "body": [
            paragraph("怀疑与 Range 请求未透传有关，移动端浏览器对 206 更敏感。"),
        ],
    },
    {
        "board": "improvements",
        "title": "希望支持批量归档已完成的反馈",
        "category": "started",
        "author": 2,
        "votes": 18,
        "comments": 3,
        "hours_ago": 60,
        "lead": "已完成的反馈长期堆在列表里，希望管理员能一次批量归档。",
        "body": [paragraph("归档后不计入看板计数，但仍可从链接访问。")],
    },
    {
        "board": "improvements",
        "title": "希望增加键盘快捷键",
        "category": None,
        "author": None,
        "votes": 7,
        "comments": 1,
        "hours_ago": 150,
        "lead": "整理反馈时希望能用快捷键切换状态和排序。",
        "body": [paragraph("例如 J/K 移动到下一条、S 切换状态。")],
    },
    {
        "board": "bugs",
        "title": "导航在窄屏下换行异常",
        "category": "planned",
        "author": 1,
        "votes": 6,
        "comments": 2,
        "hours_ago": 400,
        "lead": "屏幕宽度小于 360px 时，导航项会换行并撑高顶栏。",
        "body": [paragraph("已在 iPhone SE 尺寸复现。")],
    },
    {
        "board": "product",
        "title": "支持导出更新日志为 RSS",
        "category": None,
        "author": 2,
        "votes": 5,
        "comments": 0,
        "hours_ago": 430,
        "lead": "希望订阅更新日志，新版本发布时能收到通知。",
        "body": [paragraph("生成一个只包含已发布日志的 RSS 即可。")],
    },
]

# 帖子索引 -> 评论；parent 为本列表下标，用于演示 3 层楼中楼与提及来源。
COMMENTS: dict[int, list[dict[str, Any]]] = {
    2: [
        {
            "author": 1,
            "hours_ago": 25,
            "content": [
                paragraph_nodes(
                    text_node("我也需要这个功能。导出时麻烦 "),
                    mention_node("林小满"),
                    text_node(" 确认下普通用户的权限范围。"),
                )
            ],
        },
        {
            "author": 3,
            "parent": 0,
            "hours_ago": 24,
            "content": [
                paragraph_nodes(
                    text_node("先按 CSV 出第一版，"),
                    mention_node("林小满"),
                    text_node(" 看下字段够不够。"),
                )
            ],
        },
        {
            "author": 0,
            "parent": 1,
            "hours_ago": 23,
            "content": [
                paragraph_nodes(
                    text_node("字段没问题，"),
                    mention_node("周予安"),
                    text_node(" 记得保留原始时间戳。"),
                )
            ],
        },
    ],
}

COMMENT_TEMPLATES = (
    "这个场景我们也遇到过，希望优先排期。",
    "补充一个细节：最好支持导出后再导入。",
    "同意，先把基础能力做出来再迭代。",
    "如果能带上筛选条件就更好用了。",
    "我们下个季度会用到，先关注一下。",
    "相关问题已经整理在内部文档里。",
    "当前用脚本绕过了，但还是希望原生支持。",
    "数据量大时可能需要考虑性能。",
)


def filler_comments(
    post_index: int, hours_ago: int, count: int
) -> list[dict[str, Any]]:
    """为没有手写评论的帖子生成数量匹配的占位评论，保证 comment_count 真实。"""
    entries: list[dict[str, Any]] = []
    for index in range(count):
        # 每 5 条留一条匿名，覆盖匿名展示。
        anonymous = index % 5 == 4
        entries.append(
            {
                "author": None if anonymous else (post_index + index) % len(USERS),
                "hours_ago": hours_ago * (count - index) / (count + 1),
                "content": [
                    paragraph(
                        COMMENT_TEMPLATES[(post_index + index) % len(COMMENT_TEMPLATES)]
                    )
                ],
            }
        )
    return entries


def build_rich_post(
    nodes: list[dict[str, Any]], media: dict[str, str | None]
) -> dict[str, Any]:
    """给部分反馈追加图片 / 视频节点，验证 P1 静态渲染。"""
    extra: list[dict[str, Any]] = []
    if media["cover"] and len(nodes) >= 2:
        extra.append(image_node(media["cover"], "反馈系统界面示意图"))
    if media["video"] and len(nodes) >= 3:
        extra.append(video_node(media["video"]))
    return doc(*nodes, *extra)


CHANGELOGS = [
    {
        "title": "v0.2 更新：反馈列表与更新日志",
        "hours_ago": 48,
        "published": True,
        "lead": "看板浏览、反馈详情与更新日志已经可用，匿名访客可直接查看全部公开内容。",
        "body": [
            heading(2, "本次更新"),
            bullet_list(
                [
                    "新增看板列表与看板详情页",
                    "反馈列表支持加载更多（keyset 分页）",
                    "反馈与更新日志接入富文本渲染，支持图片与 MP4",
                    "全站跟随系统深色模式",
                ]
            ),
            paragraph("下一阶段将补齐匿名发帖、投票与评论。"),
        ],
    },
    {
        "title": "v0.1 内测版本发布",
        "hours_ago": 240,
        "published": True,
        "lead": "内部试用版本上线，包含基础看板与反馈展示能力。",
        "body": [
            ordered_list(
                [
                    "初始化数据库与迁移链",
                    "打通前后端健康检查",
                    "确定富文本 JSON 为唯一真相源",
                ]
            ),
        ],
    },
    {
        "title": "v0.3 计划：投票与评论",
        "hours_ago": 6,
        "published": False,
        "lead": "草稿：投票、楼中楼评论与匿名身份合并将在下一阶段实现。",
        "body": [paragraph("草稿状态不应出现在公开列表中。")],
    },
]

# attachments 为 ANNOUNCEMENT_ATTACHMENTS 下标；同一附件只能引用一次。
ANNOUNCEMENTS = [
    {
        "title": "反馈系统 v0.4 上线：公告与附件",
        "hours_ago": 12,
        "published": True,
        "pinned": True,
        "lead": "新增公告功能：管理员可发布公告、标注作者，并置顶其中一篇。",
        "attachments": [0],
        "body": [
            heading(2, "本次更新"),
            bullet_list(
                [
                    "支持管理员发布 / 编辑 / 撤回公告",
                    "全局只能置顶一篇公告，置顶后排在列表最前",
                    "公告显示作者与发布时间",
                    "公告附件支持任意类型文件下载",
                ]
            ),
            paragraph("详细说明见文末附件。"),
        ],
    },
    {
        "title": "每周维护窗口调整",
        "hours_ago": 72,
        "published": True,
        "pinned": False,
        "lead": "从本周起，维护窗口调整为每周三 02:00-03:00（UTC+8）。",
        "attachments": [1],
        "body": [
            paragraph("维护期间反馈系统只读，已提交的内容不会丢失。"),
            blockquote("如遇紧急问题，请通过站内反馈留言。"),
        ],
    },
    {
        "title": "匿名反馈合并说明",
        "hours_ago": 168,
        "published": True,
        "pinned": False,
        "lead": "登录后，匿名期间发布的反馈会自动归到账号下，历史投票一并合并。",
        "attachments": [],
        "body": [
            paragraph(
                "匿名身份通过 HttpOnly cookie 识别；登录时合并一次，之后不再重复迁移。"
            ),
        ],
    },
    {
        "title": "草稿：下季度路线图预告",
        "hours_ago": 2,
        "published": False,
        "pinned": False,
        "lead": "草稿：路线图还在整理，未发布前只在管理员视图中出现。",
        "attachments": [],
        "body": [paragraph("草稿内容不应出现在公开列表中。")],
    },
]


# --------------------------------------------------------------------------- #
# 写入
# --------------------------------------------------------------------------- #

# 匿名反馈的自定义昵称（展示时会追加「匿名」标记）
GUEST_NAMES = {
    4: "路过的产品经理",
    7: "夜班运维",
    11: "匿名设计师",
    15: "潜水用户",
}

# 部分匿名反馈附带浏览器 / 操作系统环境信息
GUEST_ENV_INDEXES = {4, 7}
DEMO_ENV = {
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0"
    ),
    "platform": "Win32",
    "language": "zh-CN",
    "viewport": "1920×1080",
    "timezone": "Asia/Shanghai",
}


async def seed(reset: bool) -> None:
    media = ensure_demo_media()
    attachment_files = ensure_demo_attachments()

    async with SessionLocal() as session:
        if reset:
            await session.execute(delete(AnnouncementAttachment))
            await session.execute(delete(Announcement))
            await session.execute(delete(PostTag))
            await session.execute(delete(Tag))
            await session.execute(delete(ChangelogEntry))
            await session.execute(delete(Comment))
            await session.execute(delete(PostTimelineEvent))
            await session.execute(delete(PostRequirement))
            await session.execute(delete(RequirementAssignee))
            await session.execute(delete(Requirement))
            await session.execute(delete(PostMention))
            await session.execute(delete(Post))
            await session.execute(delete(Board))
            await session.execute(delete(User))
            await session.execute(delete(Upload))
            await session.commit()

        existing = await session.scalar(select(Board.id).limit(1))
        if existing is not None:
            print("数据库已有种子数据，跳过（如需重建请加 --reset）。")
            return

        boards: dict[str, Board] = {}
        for item in BOARDS:
            board = Board(**item)
            session.add(board)
            boards[item["slug"]] = board

        users: list[User] = []
        for item in USERS:
            user = User(**item)
            session.add(user)
            users.append(user)

        await session.flush()
        user_ids = {user.display_name or user.email: user.id for user in users}

        tag_ids: dict[str, int] = {}
        for name in BUILTIN_TAGS:
            tag = Tag(
                name=name,
                normalized=name.casefold(),
                is_builtin=True,
            )
            session.add(tag)
            await session.flush()
            tag_ids[name] = tag.id

        posts: list[Post] = []
        # (post, user) 是联合主键：正文与评论可能提到同一个人，这里全局去重。
        seen_mentions: set[tuple[str, int]] = set()

        def add_mention(post_id: object, user_id: int) -> None:
            key = (str(post_id), user_id)
            if key in seen_mentions:
                return
            seen_mentions.add(key)
            session.add(PostMention(post_id=post_id, user_id=user_id))

        for index, item in enumerate(POSTS):
            nodes = [paragraph(item["lead"]), *item["body"]]
            content = build_rich_post(nodes, media)
            bind_mentions(content, user_ids)
            author = users[item["author"]] if item["author"] is not None else None
            created_at = NOW - timedelta(hours=item["hours_ago"])
            anonymous_name = None if author else GUEST_NAMES.get(index)
            client_env = None if author or index not in GUEST_ENV_INDEXES else DEMO_ENV
            post = Post(
                board_id=boards[item["board"]].id,
                title=item["title"],
                content=content,
                excerpt=item["lead"][:200],
                category=item["category"],
                status=status_for(item["category"], None),
                author_id=author.id if author else None,
                anonymous_token=None if author else f"seed-anon-{index:02d}",
                anonymous_name=anonymous_name,
                client_env=dict(client_env) if client_env else None,
                vote_count=item["votes"],
                comment_count=0,
                created_at=created_at,
                updated_at=created_at,
            )
            session.add(post)
            await session.flush()
            posts.append(post)
            for user_id in mentioned_user_ids(content):
                add_mention(post.id, user_id)
            actor_name = (
                (author.display_name or author.email)
                if author
                else (anonymous_name or "匿名用户")
            )
            session.add(
                PostTimelineEvent(
                    post_id=post.id,
                    event_type="created",
                    actor_id=author.id if author else None,
                    actor_name=actor_name,
                    to_status=None,
                    created_at=created_at,
                )
            )
            if index in (2, 3):
                # 演示：把“导出”相关的反馈提取成需求项并发布到路线图。
                # index 2 = 进行中（单品指派），index 3 = 已完成。
                planned_at = NOW - timedelta(hours=25, minutes=30)
                started_at = NOW - timedelta(hours=22)
                completed_at = NOW - timedelta(hours=20) if index == 3 else None
                owner = users[3]
                owner_name = owner.display_name or owner.email
                requirement = Requirement(
                    title=("支持导出 CSV" if index == 2 else "支持定时发布"),
                    content=build_rich_post(
                        [paragraph(item["lead"]), *item["body"]], media
                    ),
                    status="completed" if completed_at else "started",
                    priority="high" if index == 2 else "medium",
                    is_public=True,
                    started_at=started_at,
                    completed_at=completed_at,
                    completed_by_id=owner.id if completed_at else None,
                    completed_by_name=owner_name if completed_at else None,
                    created_at=planned_at,
                    updated_at=completed_at or started_at,
                )
                session.add(requirement)
                await session.flush()
                session.add(
                    PostRequirement(post_id=post.id, requirement_id=requirement.id)
                )
                session.add(
                    RequirementAssignee(
                        requirement_id=requirement.id,
                        user_id=owner.id,
                        name=owner_name,
                    )
                )
                timeline: list[tuple[str | None, str, datetime, Any]] = [
                    # 未分类 → 已计划：from 是「无分类」，写成 None 而不是旧 status 的 "open"。
                    (None, "planned", planned_at, users[0]),
                    ("planned", "started", started_at, owner),
                ]
                if completed_at is not None:
                    timeline.append(("started", "completed", completed_at, owner))
                for from_category, to_category, at, actor in timeline:
                    session.add(
                        PostTimelineEvent(
                            post_id=post.id,
                            event_type="category_changed",
                            actor_id=actor.id,
                            actor_name=actor.display_name or actor.email,
                            from_status=from_category,
                            to_status=to_category,
                            created_at=at,
                        )
                    )
            for tag_name in POST_TAGS.get(item["board"], []):
                session.add(PostTag(post_id=post.id, tag_id=tag_ids[tag_name]))

        comment_total = 0
        for post_index, post in enumerate(posts):
            entries = COMMENTS.get(post_index) or filler_comments(
                post_index,
                POSTS[post_index]["hours_ago"],
                POSTS[post_index]["comments"],
            )
            inserted: list[Comment] = []
            for entry_index, item in enumerate(entries):
                author = users[item["author"]] if item["author"] is not None else None
                created_at = NOW - timedelta(hours=item["hours_ago"])
                parent = (
                    inserted[item["parent"]] if item.get("parent") is not None else None
                )
                comment_content = {"type": "doc", "content": item["content"]}
                bind_mentions(comment_content, user_ids)
                comment = Comment(
                    post_id=post.id,
                    parent_id=parent.id if parent else None,
                    content=comment_content,
                    author_id=author.id if author else None,
                    anonymous_token=(
                        None
                        if author
                        else f"seed-comment-{post_index:02d}-{entry_index:02d}"
                    ),
                    created_at=created_at,
                    updated_at=created_at,
                )
                session.add(comment)
                await session.flush()
                inserted.append(comment)
                for user_id in mentioned_user_ids(comment_content):
                    add_mention(post.id, user_id)
            post.comment_count = len(entries)
            comment_total += len(entries)

        for item in REQUIREMENTS:
            created_hours, started_hours, completed_hours = item["hours"]
            created_at = NOW - timedelta(hours=created_hours)
            started_at = NOW - timedelta(hours=started_hours) if started_hours else None
            completed_at = (
                NOW - timedelta(hours=completed_hours) if completed_hours else None
            )
            owner = users[item["assignees"][0]] if item["assignees"] else None
            owner_name = (owner.display_name or owner.email) if owner else None
            requirement = Requirement(
                title=item["title"],
                content=build_rich_post([paragraph(item["lead"])], media),
                status=item["status"],
                priority=item["priority"],
                is_public=item["is_public"],
                started_at=started_at,
                completed_at=completed_at,
                completed_by_id=owner.id if completed_at and owner else None,
                completed_by_name=owner_name if completed_at else None,
                created_at=created_at,
                updated_at=completed_at or started_at or created_at,
            )
            session.add(requirement)
            await session.flush()
            for assignee_index in item["assignees"]:
                assignee = users[assignee_index]
                session.add(
                    RequirementAssignee(
                        requirement_id=requirement.id,
                        user_id=assignee.id,
                        name=assignee.display_name or assignee.email,
                    )
                )
            for post_index in item["posts"]:
                session.add(
                    PostRequirement(
                        post_id=posts[post_index].id,
                        requirement_id=requirement.id,
                    )
                )

        for item in CHANGELOGS:
            created_at = NOW - timedelta(hours=item["hours_ago"])
            nodes = [paragraph(item["lead"]), *item["body"]]
            session.add(
                ChangelogEntry(
                    title=item["title"],
                    content=build_rich_post(nodes, media),
                    excerpt=item["lead"][:200],
                    is_published=item["published"],
                    published_at=created_at if item["published"] else None,
                    created_at=created_at,
                    updated_at=created_at,
                )
            )

        admin = users[0]
        for item in ANNOUNCEMENTS:
            created_at = NOW - timedelta(hours=item["hours_ago"])
            nodes = [paragraph(item["lead"]), *item["body"]]
            announcement = Announcement(
                title=item["title"],
                content=build_rich_post(nodes, media),
                excerpt=item["lead"][:200],
                is_published=item["published"],
                is_pinned=item["pinned"],
                published_at=created_at if item["published"] else None,
                author_name=admin.display_name or admin.email,
                created_at=created_at,
                updated_at=created_at,
            )
            session.add(announcement)
            await session.flush()
            for index in item["attachments"]:
                # RustFS 不可用时 ensure_demo_attachments() 返回空列表，这里整段跳过，
                # 不要让种子数据因为附件不可用而失败。
                if index >= len(attachment_files):
                    continue
                attachment = attachment_files[index]
                session.add(
                    Upload(
                        object_key=str(attachment["object_key"]),
                        identity=f"user:{admin.id}",
                        purpose="announcement_attachment",
                        content_type=str(attachment["content_type"]),
                        size=int(attachment["size"]),
                        created_at=created_at,
                    )
                )
                # Upload 没有 relationship，先落库再插附件行，否则 FK 顺序不保证。
                await session.flush()
                session.add(
                    AnnouncementAttachment(
                        announcement_id=announcement.id,
                        object_key=str(attachment["object_key"]),
                        filename=str(attachment["filename"]),
                        content_type=str(attachment["content_type"]),
                        size=int(attachment["size"]),
                    )
                )

        await session.commit()

    print(
        f"种子数据写入完成：{len(BOARDS)} 个看板 / {len(POSTS)} 条反馈 / "
        f"{comment_total} 条评论 / "
        f"{len(REQUIREMENTS) + 2} 个需求项 / "
        f"{len(CHANGELOGS)} 条更新日志 / {len(ANNOUNCEMENTS)} 条公告"
    )
    if media["cover"]:
        print(f"演示媒体：{STORAGE_DIR}")
    if attachment_files:
        print(f"公告附件：{len(attachment_files)} 个（可经公告详情下载）")


def main() -> None:
    parser = argparse.ArgumentParser(description="写入开发种子数据")
    parser.add_argument("--reset", action="store_true", help="先清空业务表再写入")
    args = parser.parse_args()
    asyncio.run(_run(args.reset))


async def _run(reset: bool) -> None:
    try:
        await seed(reset)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    main()
