# API 与权限说明

前缀 `/api/v1`（SSO 为 `/api/sso`）。所有错误统一为：

```json
{ "detail": "看板不存在", "code": "BOARD_NOT_FOUND" }
```

## 1. 身份模型

| 身份 | 来源 | 能做什么 |
|---|---|---|
| 未识别 | 无 cookie | 只读公开内容 |
| 匿名 | 首次写操作签发 `feedback_anonymous`（HttpOnly 签名 cookie） | 发帖 / 投票 / 评论（受看板匿名开关限制）、编辑自己的匿名帖、上传 |
| 用户 | SSO 签发 access + refresh cookie | 匿名全部能力 + 编辑/关闭自己的反馈 |
| 管理员 | 数据库 `users.role='admin'`，由系统管理员在用户管理页授予 | 状态任意流转、编辑任意反馈、更新日志 / 公告 / 看板 / 标签全部写操作 |
| 系统管理员 | **仅** `ADMIN_EMAILS` 命中的登录用户，请求时派生 | 管理员全部能力 + 提升 / 降级管理员 |

角色分两个来源，但只有一个权威：

- **系统管理员不落库**，每次请求按 `ADMIN_EMAILS` 计算，所以移出该变量后下一次请求即失去权限，
  且没有接口能授予或撤销它；
- **管理员**是数据库里的 `users.role='admin'`，登录不再按 `ADMIN_EMAILS` 覆写它；
- `GET /api/v1/auth/me` 返回三值 `role: "user"|"admin"|"system_admin"`，`is_admin` 在前两者
  与 `system_admin` 下都为真，`is_system_admin` 仅对系统管理员为真。

## 2. 权限矩阵

| 操作 | 未识别 | 匿名 | 用户 | 管理员 | 系统管理员 |
|---|---|---|---|---|---|
| 浏览看板 / 反馈 / 已发布日志 | 看板 `permissions.view` | 看板 `permissions.view` | 看板 `permissions.view` | ✅ | ✅ |
| 浏览草稿日志 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 发帖 / 投票 / 评论（可参与） | 看板 `permissions.act` | 看板 `permissions.act` | 看板 `permissions.act` | ✅ | ✅ |
| 编辑自己的反馈 / 标签 | ❌ | 未 closed 时 ✅（凭匿名 cookie 证明归属，不能迁看板） | 未 closed 时 ✅ | ✅（含 closed） | ✅（含 closed） |
| 设置反馈分类（`PATCH /posts/{id}/category`） | ❌ | ❌ | ❌ | ✅ | ✅ |
| 关闭自己的反馈（`POST /posts/{id}/close`） | ❌ | ❌ | ✅（单向） | ✅ | ✅ |
| 重新打开被作者关闭的反馈 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 建 / 改 / 删需求项，指派、关联反馈 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 认领 / 退出需求项（只能动自己） | ❌ | ❌ | ❌ | ✅ | ✅ |
| 浏览公开路线图 | ✅（只含 `is_public` 的项） | ✅ | ✅ | ✅ | ✅ |
| 查看用户目录 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 查看数据统计（全站计数与分布） | ❌ | ❌ | ❌ | ✅ | ✅ |
| 查看数据统计（全站计数与分布） | ❌ | ❌ | ❌ | ✅ | ✅ |
| 维护内置标签 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 查看审计日志 / 清理上传对象 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 更新日志写 / 发布 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 提升 / 降级管理员 | ❌ | ❌ | ❌ | ❌（403 `SYSTEM_ADMIN_REQUIRED`） | ✅ |

未登录访问管理员前端路由返回 **404**（不暴露入口）；后端返回 403 `ADMIN_REQUIRED`
（角色管理接口在非系统管理员时返回 403 `SYSTEM_ADMIN_REQUIRED`）。

### 看板权限

每个看板只有**两个**阈值，都存在 `boards.permissions` 单列 JSON 里，取值
`anonymous < user < admin`：

| 键 | 含义 | 约束 |
|---|---|---|
| `view` | 可查看 | 看板能否出现在列表、详情、聚合流、搜索、作者候选、标签计数、首页；其反馈能否被读取 |
| `act` | 参与 | 发布反馈、投票 / 取消、评论 |

- 阈值 `anonymous`：谁都能（未识别访客也算，写操作会先签到匿名身份）；
- 阈值 `user`：仅登录用户，匿名被拒；
- 阈值 `admin`：仅管理员；
- **管理员恒可**：`admin` 是阶梯顶端，两个键都挡不住管理员；
- 「匿名能做 ⇒ 普通用户也能做」是这条序的结构性结果，不是需要校验的约束。

**不可查看 ⇒ 不可参与**：判定是 `can_act = role ≥ act ∧ can_view`，
所以即使库里出现 `view: admin` + `act: anonymous` 这种脏组合，匿名也拿不到参与权。
写入侧另有一道校验：`level(act) ≥ level(view)`，请求体或 PATCH 合并结果不满足时返回
`422 BOARD_PERMISSIONS_INVALID`。

**看不见就是不存在**：低于 `view` 阈值的身份在**任何**读路径上都拿不到该看板及其反馈，
统一返回 `404`（`BOARD_NOT_FOUND` / `POST_NOT_FOUND`），而不是 403——403 会暴露
「这里有个你看不到的东西」。聚合列表、搜索、作者候选、标签计数、正文引用标题、
首页统计与最近反馈都按同一条件过滤（SQL 侧 join，配 keyset 分页不出错）。

参与被拒时的错误码：`ANONYMOUS_ACTION_DISABLED` / `USER_ACTION_DISABLED`，
文案「该看板当前不允许你的身份参与」。这些阈值不影响编辑已有内容（编辑权见 §3 编辑反馈）。

## 3. 反馈的 status 与分类

反馈有两个字段，但只有一个是**人工填写**的：

- `category`（人工，管理员）：`backlog / planned / started / completed / not_planned / duplicate`，
  也可为 `null`（未分类）。
- `status`（派生）：`open / closed`。规则只有一条：
  `category` 属于 `completed / not_planned / duplicate`，或作者主动关闭（`closed_at` 非空）
  ⇒ `closed`，否则 `open`。**没有任何接口单独写 status**。

```
category:  null      backlog   planned   started   completed   not_planned   duplicate
status:    open      open      open      open      closed      closed        closed
closed_at: (作者关闭时非空，与 category 无关，但同样会让 status 变 closed)
```

- 设置分类：`PATCH /v1/posts/{id}/category`，`{category: <值>|null}`，仅管理员。
- 作者关闭：`POST /v1/posts/{id}/close`，仅登录作者本人，单向（再关返回 `409 POST_ALREADY_CLOSED`）；
  写 `closed_at` / `closed_by_id` 与时间线 `closed_by_author`。匿名作者不具备这个权利。
- 管理员重开：`POST /v1/posts/{id}/reopen`，只清 `closed_at`；
  分类是终态时 `status` 仍是 `closed`，需要同时改分类。
- `closed` 冻结：不可编辑、不可新投票、不可新评论；已有数据保留，管理员重开后恢复。
- 每次分类变化写入 `post_timeline_events`（`category_changed`，两列承载分类值），
  同时记审计日志 `post.category`；作者关闭 / 重开分别是 `post.close` / `post.reopen`。

### 时间线与相关需求项

`GET /v1/posts/{id}` 的 `PostDetail` 额外返回：

```json
{
  "timeline": [
    {
      "id": 1,
      "event_type": "created",
      "from_status": null,
      "to_status": null,
      "actor_name": "Alice",
      "created_at": "2026-05-01T12:00:00+00:00"
    }
  ],
  "category": "planned",
  "status": "open",
  "closed_at": null,
  "requirements": [
    {
      "id": "0f1d2c3b-...",
      "title": "支持导出 CSV",
      "status": "started",
      "priority": "high",
      "is_public": true
    }
  ],
  "can_manage_category": false,
  "can_manage_requirements": false,
  "can_reopen": false,
  "previous": [
    { "id": "...", "title": "更早的一条", "created_at": "2026-04-28T12:00:00+00:00" }
  ],
  "next": [],
  "references": [{ "id": "...", "title": "被引用的反馈" }]
}
```

- `previous` / `next`：同看板下比当前反馈更早 / 更晚的各 5 条（`(created_at, id)` 排序，均按时间正序返回），
  供详情页左侧相邻反馈列表使用；不区分状态，不含当前这条。

- `event_type`：`created` / `category_changed` / `closed_by_author` / `reopened` / `edited`。
  `from_status` / `to_status` 两列承载**分类值**（列名沿用历史命名，`null` = 未分类）。
- 发帖时自动记录 `created`；迁移会为历史反馈回填一条 `created`。
- `can_manage_category` / `can_manage_requirements` / `can_reopen` 由服务端按身份算好，前端只用做入口显隐。
- `can_edit` 镜像 `PATCH /v1/posts/{id}` 的放行结果（管理员 / 登录作者 / 匿名 cookie 持有者，
  且未被 `closed` 冻结）；`can_close` 仅对「未关闭的登录作者」为真。
- `contact`（联系方式）**只对作者本人（含匿名 cookie 持有者）与管理员返回**，其他任何查看者
  恒为 `null`；列表 / 筛选 / 导出接口从不包含该字段。前端以「字段有值」作为渲染依据。
- `requirements`：关联需求项摘要。**非管理员只拿到 `is_public=true` 的项**；
  列表接口（`/v1/posts`）不返回这个字段（避免 N+1）。
- @ 提及**不再**授予任何任务权限（`post_mentions` 仅为将来的站内信保留写入，当前无读路径）。

### 编辑反馈

`PATCH /v1/posts/{id}` 接受 `title` / `content` / `tags` / `board_slug` / `contact`，字段缺省表示不改；
作者与管理员可调用（`closed` 仅管理员），编辑即覆盖、无版本历史。

- **作者可以是登录用户，也可以是匿名帖的 cookie 持有者**：匿名 cookie（HMAC 签名 + HttpOnly）
  与 `posts.anonymous_token` 常量时间比对命中即视为作者。cookie 过期即失去编辑权；
  登录时 `merge_anonymous_identity` 会把 `anonymous_token` 换成 `author_id`，此后用账号编辑。
  决策记录见 `docs/adr/0001-anonymous-post-edit.md`。
- 匿名作者**只能改** `title` / `content` / `tags`；带 `board_slug` 返回 `403 POST_BOARD_MOVE_FORBIDDEN`。
  看板阈值只约束新增的发布 / 投票 / 评论，改阈值后存量匿名帖仍可编辑。
- `board_slug` 用于把反馈迁到另一个看板，只能指定**存在的看板**，否则 `404 BOARD_NOT_FOUND`。
- **确有字段变化**的编辑会追加一条 `edited` 时间线事件（管理员编辑也写），`actor_name` 沿用
  `created` 的规则：登录用户取显示名，匿名作者取昵称，都没有则「匿名用户」。
  字段值没变、只是重提交同内容的请求不会新增事件（但仍计入 `post_edit` 限流）。
- 编辑限流 `post_edit`：600 秒内 20 次，超出返回 `429 RATE_LIMITED`。
- 管理员编辑额外写审计日志 `post.update`（含 `board_changed` 等字段标记与 IP），与时间线并存。
  `contact` 只记 `contact_changed` 布尔，**不写明文**。
- `contact`：不传或 `null` 表示不改，传空串 / 纯空白表示清空；去首尾空白后写入（≤200 字符，
  不做电话 / 邮箱等格式校验）。匿名作者也可修改自己帖的联系方式。
- `closed` 的反馈对作者（含匿名）返回 `403 POST_CLOSED`，管理员不受限。

## 4. 标签

- 发帖与编辑请求都接受 `tags: string[]`（≤5 个，单个 ≤24 字符）；发帖时匿名作者也可直接创建标签。
- 标签名按 `casefold` 归一化去重，展示保留首次写入的写法；同名标签全局复用。
- 作者可修改自己反馈的标签（`closed` 除外）；管理员可修改任意反馈的标签。
- 管理员可在 `/admin/tags` 维护**内置标签**；内置标签会出现在发布/编辑反馈的推荐列表中，普通标签不会。
- 公开接口 `GET /tags` 默认只返回内置标签；`GET /tags?include_custom=true` 返回全部标签，
  供列表筛选器使用。管理员 `GET /admin/tags` 同样返回全部标签及使用数。
- `post_count` 只统计全部看板的反馈；带 `board=<slug>` 时只统计该看板的反馈
  （筛选器 badge 因此与当前看板一致，不再显示全站计数）。
- 删除标签会从所有反馈上移除关联，但不会删除反馈本身。

### 列表筛选参数

反馈列表（`/posts` 与 `/boards/{slug}/posts`）的筛选参数可组合，全部为可选：

```http
GET /api/v1/posts?category=planned&category=duplicate&tag=Bug&author=Alice&sort=top&q=崩溃
```

- `category=` 可重复，多个值之间是 **OR**；取值 `backlog|planned|started|completed|not_planned|duplicate`
  ＋ 哨兵值 `unclassified`（对应 `category IS NULL`），非法取值返回 `422`。
  `status` 参数已下线：它是分类的派生值，筛选请直接用 `category`。
- `tag=` 可重复，标签名按 `casefold` 匹配，最多 5 个，超过返回 `400 TAG_LIMIT`；多个标签之间是 **OR**。
- `author=` 精确匹配**登录作者的显示名**或**匿名昵称**（两者同一命名空间，匿名帖不带 `author_id`）。
- 不存在的标签 / 作者返回空列表，不报错。
- 切换任一筛选条件时必须丢弃旧 `cursor`。

### 作者候选

```http
GET /api/v1/posts/authors?board=product
```

返回 `[{ name, post_count }]`，供列表筛选器下拉使用：登录作者的显示名与匿名昵称合并去重，
`post_count` 只统计全部看板（带 `board=` 时只统计该看板），按使用量降序。该接口不返回
`author_id`，也不提供匿名帖与账号的对应关系。

## 5. 更新日志语义

- 创建即为草稿：`is_published=false`、`published_at=null`，仅管理员可见。
- 发布：`is_published=true`、`published_at=now()`。
- 撤回：`is_published=false`，**保留 `published_at`** 供审计。
- 编辑即覆盖，无版本历史。

## 5.1 公告语义

公告与更新日志类似，但增加**置顶**与**作者标注**：

- 创建即为草稿，仅管理员可见；发布 / 撤回规则与更新日志一致。
- `author_name` 为创建时管理员显示名（无显示名取邮箱）的快照，后续编辑不改写。
- `is_pinned` 全局最多一篇：置顶某篇会自动取消其他公告的置顶；置顶只允许已发布公告。
- 撤回发布会同时取消置顶。
- 列表按「置顶一篇 + 其余按创建时间倒序」返回；置顶只出现在第一页，不参与游标分页。
- 公告正文附件：与更新日志同一套规则，purpose 为 `announcement_attachment`（仅管理员、不限 content-type、
  以 `application/octet-stream` 存储、最多 10 个），下载走 `GET /v1/announcements/{id}/attachments/{attachment_id}`。
- 富文本中的图片 / 视频走 `announcement_image` / `announcement_video` purpose。

## 6. 分页

keyset 分页。响应：

```json
{ "items": [ ... ], "next_cursor": "eyJ0IjoiMjAyNi0xMC0yNFQxMjowMDowMCIsImkiOiJ1dWlkIn0" }
```

- `limit` 1–100（默认 20；前端反馈列表用 10）。
- 下一页传 `cursor=<next_cursor>`；`next_cursor=null` 表示结束。
- 游标无效返回 `400 INVALID_CURSOR`。

反馈列表额外支持：

| 参数 | 值 | 说明 |
|---|---|---|
| `status` | `open / planned / in_progress / completed / closed` | 按状态筛选；非法值 422 |
| `sort` | `recent`（默认）/ `top` | `recent` 按 `(created_at, id)`；`top` 按 `(vote_count, id)` 降序 |
| `q` | 1–100 字符 | 按标题与摘要做大小写不敏感模糊匹配；`%`/`_` 按字面量处理 |
| `tag` | 可重复，≤5 个 | 标签筛选，大小写不敏感，多个标签为 OR |

两种排序各自使用对应的 keyset 游标，切换排序或筛选时必须丢弃旧 `cursor`。搜索、状态、标签与排序可以组合使用，游标同样需要丢弃。

## 7. 限流

固定窗口 + 数据库计数表（无 Redis），多 worker 共享：

| action | 窗口 | 上限 | 触发接口 |
|---|---|---|---|
| vote | 1 分钟 | 20 | POST/DELETE `/posts/{id}/vote` |
| post | 10 分钟 | 5 | POST `/boards/{slug}/posts` |
| post_edit | 10 分钟 | 20 | PATCH `/posts/{id}`（通过权限校验后计数，含无变化的重复提交） |
| comment | 1 分钟 | 10 | POST `/posts/{id}/comments` |

超限返回 `429 RATE_LIMITED`，事务回滚；每小时清理 1 小时前的窗口。

## 8. 上传与富文本

### presign

`POST /api/v1/uploads/presign`

```json
{ "filename": "cover.png", "content_type": "image/png", "purpose": "post_image", "size": 123456 }
```

- purpose：`post_image` / `post_video` / `comment_image` / `comment_video` / `changelog_image` /
  `changelog_video` / `changelog_attachment` / `announcement_image` / `announcement_video` /
  `announcement_attachment` / `requirement_image`
- 图片：PNG / JPEG / WebP / GIF；视频：仅 `video/mp4`；单文件 ≤ `UPLOAD_MAX_BYTES`（默认 100MB）
- `changelog_attachment` / `announcement_attachment` 与 `requirement_image` 仅管理员可用；
  附件**不限制 content-type**，对象以 `application/octet-stream` 存储，下载走受控接口并强制
  `Content-Disposition: attachment`；`requirement_image` 与其它图片一样限制图片类型
- 返回 `object_key`、`upload_url`、`method: "PUT"`、`headers`
- `upload_url` 是站点相对路径（`/<BASE_PATH>/<S3_BUCKET>/...`，根部署即 `/storage/...`），浏览器按当前访问的 origin 补全协议与端口；
  签名 Host 取自本次请求的 `Host`，因此 `http` / `https`（含前置反代）都能直传
- 浏览器 `PUT` 时必须原样携带返回的 `Content-Type`（参与 SigV4 签名）；`object_key` 由服务端生成

### 更新日志附件

创建 / 编辑更新日志时传 `attachments`（最多 10 个），先通过 presign 上传，再提交元数据：

```json
{
  "title": "v1.1 发布说明",
  "content": { "type": "doc", "content": [] },
  "attachments": [
    { "object_key": "uploads/<uuid>.bin", "filename": "release.zip" }
  ]
}
```

- 附件必须是**当前管理员**的 `Upload`，且 purpose 为 `changelog_attachment`；否则 400 `INVALID_ATTACHMENT`
- 例外：**本文已有**的附件可以原样回传（object_key 与当前附件行一致），不校验上传人——
  否则换个人编辑就会因归属校验整次保存失败；类型 / 大小沿用原附件行
- `filename` 仅作下载展示，服务端会去掉路径与控制字符；真实类型 / 大小取自 Upload 记录
- 附件下载：`GET /v1/changelogs/{id}/attachments/{attachment_id}`
  - 强制 `application/octet-stream` + `attachment`，防止 HTML/SVG 等在同源内联执行
  - 草稿附件仅管理员可下载；已发布日志的附件公开可下载
  - 公开详情响应不返回 `object_key`，避免绕过受控下载接口

### 富文本校验

反馈、更新日志、公告与评论正文均为 Tiptap JSON：

- 顶层必须 `doc`；payload ≤ 256KB；深度 ≤ 8；节点 ≤ 2000；单文本 ≤ 20000 字符
- 评论正文的纯文本总长度 ≤ 2000 字，且不能为空（只有图片 / 视频也算有效内容）
- 节点与 mark 白名单（未知节点 / 标记直接拒绝）；链接仅 http(s)
- `mention` 节点只存 `id` 与 `label`（≤128 字符），仅作为内联文本渲染，`label` 必填；
  候选名单来自公开接口 `GET /v1/admins`，摘要拼接为 `@label`
- `postRef` 节点引用另一条反馈，只存 `id`（UUID）与 `title`（≤200 字符），编辑器从公开反馈列表选取；
  渲染时标题取库里最新值，**引用目标被删除后不展示**；反馈详情额外返回
  `references: [{id, title}]`（按正文出现顺序去重），用于正文末尾的链接列表
- `image` / `video` 的 `src` 必须是**当前身份**的 `Upload`，且 purpose / content_type 匹配，否则 `400 INVALID_CONTENT`
  - 反馈：`post_image` / `post_video`；评论：`comment_image` / `comment_video`；
    更新日志：`changelog_image` / `changelog_video`；公告：`announcement_image` / `announcement_video`
- 编辑时允许保留原内容中已存在的媒体 key（历史数据或他人上传），新增媒体仍必须是编辑者自己的 `Upload`

创建评论的请求体：

```json
{
  "content": { "type": "doc", "content": [] },
  "parent_id": null
}
```

超过 3 层时服务端会挂到根评论，并在正文前插入「回复 @xxx：」段落。

### 未引用对象清理

`POST /api/v1/admin/uploads/cleanup?dry_run=false&grace_hours=24`（管理员）

- 扫描 `uploads` 表中创建超过 `grace_hours`（默认 24，最大 720）的记录；
- 只保留在反馈 / 评论 / 更新日志 / 公告 / 需求项富文本，或 `changelog_attachments` / `announcement_attachments` 中出现的 object key；
- 未引用对象从 RustFS 删除，并删除对应 `Upload` 行；单次最多删除 200 条，
  但会继续向后扫描（已引用记录不会阻塞后续孤儿对象）；
- `dry_run=true` 只返回可清理数量，不删除任何对象；
- 也可用 CLI `python -m scripts.cleanup_uploads` 执行并写入 `upload.cleanup` 审计记录。

## 9. 用户目录

`GET /api/v1/admin/users?limit=30&before_id=&q=&role=`（管理员）

```json
{
  "items": [
    {
      "id": 3,
      "email": "alice@example.com",
      "display_name": "Alice",
      "role": "system_admin",
      "is_system_admin": true,
      "sso_provider": "sso",
      "post_count": 7,
      "comment_count": 2,
      "created_at": "2026-04-01T12:00:00+00:00"
    }
  ],
  "next_cursor": "3"
}
```

- **只读部分**：账号由 SSO 首次登录时 JIT 创建，不提供改邮箱 / 停用 / 删除接口。
  `role` 是**有效角色**：`system_admin`（邮箱命中 `ADMIN_EMAILS`）、`admin`（数据库授予）、`user`；
  同时返回 `is_system_admin` 便于界面区分徒标。
- `role=` 筛选同样接受三值：`system_admin` 按 env 邮箱集合匹配；`admin` / `user` 会排除 env 命中的行，
  避免同一个人同时出现在两个桶里。
- 只覆盖登录过的账号；匿名身份的反馈（`author_id IS NULL`）不计入任何人的统计。
- `q` 同时匹配 `email` 与 `display_name`（`%` `_` `\` 按字面转义）。
- 分页为 `id` 倒序 keyset：`before_id` 传上一页 `next_cursor`，`next_cursor` 为 `null` 表示没有更多。
- `post_count` / `comment_count` 统计该账号已关联的反馈与评论。

`PATCH /api/v1/admin/users/{id}/role`（系统管理员）

```json
{ "role": "admin" }
```

- 只能在 `user` / `admin` 之间切换；返回更新后的用户项（与列表项同构）。
- 非系统管理员：403 `SYSTEM_ADMIN_REQUIRED`；目标不存在：404 `USER_NOT_FOUND`。
- 目标是系统管理员（邮箱命中 `ADMIN_EMAILS`）：409 `CANNOT_CHANGE_SYSTEM_ADMIN`，无论请求什么角色。
- 幂等：重复提交同一角色仍返回 200。
- 与过去不同，角色**不会**在下次登录时被覆盖；要让一个管理员彻底失权，需先降级再从 `ADMIN_EMAILS` 移除。
- 每次调用写一条 `user.role_change` 审计（`detail` 含 `email` / `from` / `to` / `noop`）。

## 10. 需求项与公开路线图

需求项是工作的最小单位：可以聚合多条反馈，也可以没有任何反馈独立存在。
`status` 与反馈的 `category` 是两个独立事实，**不做联动**（见 `docs/adr/0004-requirement-items.md`）。

### 10.1 管理员接口

`GET /api/v1/admin/requirements?limit=30&before=&status=&priority=&assignee=&is_public=&post=&q=`

```json
{
  "items": [
    {
      "id": "0f1d2c3b-...",
      "title": "支持导出 CSV",
      "status": "started",
      "priority": "high",
      "is_public": true,
      "assignees": [{ "user_id": 3, "name": "林小满" }],
      "post_count": 2,
      "started_at": "2026-04-01T12:00:00+00:00",
      "completed_at": null,
      "completed_by_name": null,
      "created_at": "2026-03-28T12:00:00+00:00",
      "updated_at": "2026-04-01T12:00:00+00:00"
    }
  ],
  "next_cursor": null
}
```

- `status` / `priority` 可重复传参，多个值之间为 OR。
- `assignee`：`me`（指派给我）/ `unassigned`（无人负责）/ 具体管理员 id。
- `post`：只看关联了该反馈的需求项；`q` 按标题模糊搜索。
- 排序固定 `created_at` 倒序；`before` 传上一页 `next_cursor`（无效游标 `400 INVALID_CURSOR`）。

写接口：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/v1/admin/requirements` | `title` / `content?` / `priority?` / `is_public?` / `assignee_ids?` / `post_ids?`；「从反馈提取」= 预填标题后传 `post_ids` |
| PATCH | `/v1/admin/requirements/{id}` | 改 `title` / `content` / `priority` / `is_public` |
| POST | `/v1/admin/requirements/{id}/status` | `{status}`，见下方状态机 |
| PUT | `/v1/admin/requirements/{id}/assignees` | 全量替换 `{user_ids}`；只接受管理员账号，否则 `422 ASSIGNEE_NOT_FOUND` |
| POST / DELETE | `/v1/admin/requirements/{id}/claim` | 认领 / 退出，**只能动自己**；已完成项认领 → `409 REQUIREMENT_COMPLETED` |
| PUT | `/v1/admin/requirements/{id}/posts` | 全量替换 `{post_ids}`；`post` 不存在 → `404 POST_NOT_FOUND` |
| DELETE | `/v1/admin/requirements/{id}` | 级联删关联与指派，不改反馈的 `category` |

**状态机**：`planned → started → completed`，允许任意回退到 `planned` / `started`；
禁止 `planned` 直接跳 `completed`（`409 REQUIREMENT_STATUS_INVALID`）。
进 `started` 只在 `started_at IS NULL` 时写一次（回退不清空），进 `completed` 写
`completed_at` / `completed_by_id` / `completed_by_name`，离开 `completed` 时三者清空。
没有 `cancelled`：不做的需求项直接删除（审计兼底）。

**指派与认领**：`PUT .../assignees` 全量替换（任何一个管理员都可以增删，否则误指派只能删项）；
`claim` 端点只能加 / 删自己，时间线与审计能区分「被指派」与「认领」。

### 10.2 公开路线图

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/v1/roadmap` | `{planned, started, completed, completed_next_cursor}`；只含 `is_public=true` 的项 |
| GET | `/v1/roadmap/{id}` | 项详情 + `related_posts`；非公开 / 不存在都返回 `404 REQUIREMENT_NOT_FOUND` |

- `planned` / `started` 每栏按 `priority`（高→低）再按 `created_at` 倒序，每栏最多 100 条、不分页；
  `completed` 按 `completed_at` 倒序 keyset 分页（默认 20、最多 100，游标参数 `completed_cursor`）。
- 详情页的 `related_posts` 按当前身份**过滤不可查看的看板**（与 `/v1/posts/{id}` 同一套 404 语义），
  每页 20 条（游标参数 `related_cursor`）；页面上的关联反馈卡片用 `board_name` 展示看板名。
- 公开响应**不包含任何计数**（不返回 `post_count` / `vote_count` / `comment_count`）；
  优先级（高 / 中 / 低）与**指派人展示名**（`assignees: string[]`）对外可见：
  只给名字，不带用户 id，没填显示名的人只露邮箱 `@` 之前的部分。
- 还有 `assigned_to_me: boolean`（当前身份是否已认领）：管理员在公开页直接认领 / 退出时
  靠它决定显示哪个按钮，匿名访问恒为 `false`。
- 撤销 `is_public` 或删除后，对外一律 404（沿用「看不见就是不存在」）。
- 富文本正文里的图片走 `/storage/<key>`（能力 URL，无鉴权），与反馈图片的现状一致。

## 11. 审计日志

`GET /api/v1/admin/audit-logs?limit=50&before_id=&action=`（管理员）

```json
{
  "items": [
    {
      "id": 42,
      "actor_email": "admin@example.com",
      "action": "board.update",
      "target_type": "board",
      "target_id": "3",
      "detail": { "name": "新名称" },
      "ip": "203.0.113.10",
      "created_at": "2026-10-25T00:00:00+00:00"
    }
  ],
  "next_cursor": "42"
}
```

- 仅追加，不随目标对象删除；actor 被删除后保留邮箱快照。
- 记录动作：`board.create/update/delete`、`tag.create/delete`、`post.update`（管理员）、
  `post.category`、`post.close`、`post.reopen`、`post.delete`、`comment.delete`、
  `requirement.create/update/delete/status/assignees/claim/unclaim/posts`、
  `changelog.create/update/delete/publish/unpublish`、`upload.cleanup`、`user.role_change`、
  `announcement.create/update/delete/publish/unpublish/pin/unpin`。
- `action` 精确筛选；`before_id` 为上一页最后一条的 `id`；按 `id` 倒序。
- 审计写入失败 best-effort：记录服务端日志，不回滚已提交的业务操作。

## 11.5 首页（dashboard）

`GET /v1/dashboard` 是首页唯一的读接口，一次性返回全部板块，避免前端编排多个请求的失败组合。
无查询参数，各块条数是服务端常量（最近反馈 8、公告 3、更新日志 5）。

| 字段 | 内容 |
|---|---|
| `counts` | `posts` 反馈总数 / `unclosed`（`status != closed`）/ `recent`（`created_at >= now - 7×24h`）/ `boards` 看板数 |
| `recent_posts` | 跨看板最新 8 条 `PostSummary`（自带 `board_slug` / `board_name`，不含 `contact`） |
| `announcements` | 已发布公告最多 3 条，**置顶优先**，其余按创建时间倒序 |
| `changelogs` | 已发布更新日志最多 5 条，按创建时间倒序（与 `/v1/changelogs` 列表同序） |

- 公开：未识别访客也返回 200，且**不**顺手签发匿名 cookie（纯读路径）。
- 草稿（公告 / 更新日志）对**任何身份**都不返回，管理员也一样；要看草稿走各自列表页的 `include_drafts`。
- 计数在数据库侧聚合（`COUNT` + `CASE`），不把整表读进内存。
- 响应**按身份过滤**：不可查看看板的反馈不出现在 `recent_posts` 里，`counts` 也只统计可见看板
  （否则总数会泄露隐藏看板的存在）。看板列表本身要看 `GET /v1/boards`。

## 11.6 数据统计（管理员）

`GET /v1/admin/stats?days=30` 是统计页唯一的读接口，一次返回指标卡与三张图的数据。
`days` 只接受 **7 / 30 / 90**（默认 30），其余返回 `422 INVALID_STATS_WINDOW`。

| 字段 | 内容 |
|---|---|
| `counts` | `posts` 总数 / `unclosed`（`status != closed`）/ `closed` / `recent`（滚动 7×24h，与首页同口径）/ `active_users`（窗口内活跃登录用户数）/ `active_anonymous`（窗口内活跃匿名设备数）/ `requirements_open` / `requirements_done`；**前四项随 `board` 走**，其余与 `board` 无关 |
| `series` | `[{date, count}]`，**按自然日（UTC）分桶，长度恒等于 `days`**，缺失的日期由服务端零填充；随 `board` 走 |
| `active_user_series` | `[{date, counts}]`：每日活跃人数**按人拆开**，`counts` 的键为 `u<user_id>` / `anonymous` / `other`；与 `series` 同长度、同样零填充 |
| `top_users` | `[{user_id, name, actions}]`，窗口内动作数最多的 **Top 5** 登录用户，`actions` = 发帖 + 评论 + 投票；同数按 `user_id` 升序 |
| `requirements` | `{total, open, done, unassigned, completion_rate, avg_days}`，见下方需求项口径 |
| `requirement_series` | `[{date, created, completed}]`，按 `created_at` / `completed_at` 分天，长度 = `days`、零填充 |
| `requirement_assignees` | `[{name, open, done}]`，按名下属需求项数降序的 **Top 5** 负责人（名字用快照，成员被删也还在；多人指派下按人去重聚合） |
| `category_breakdown` | 七个分类**恒定全返回**（含未分类，缺的填 0），顺序固定 `null / backlog / planned / started / completed / not_planned / duplicate`；传 `board=` 时**只统计该看板** |
| `board_breakdown` | `[{slug, name, count}]`，**含 0 反馈的看板**，按 `count` 倒序、`name` 升序；不带描述与权限阈值；**不受 `board` 影响**（否则筛完只剩一根柱子，也正好是下拉的数据源） |
| `board` | 实际生效的看板筛选 `{slug, name}`；未传或 `slug` 不存在时为 `null` |

两个刻意的取舍（详见 `docs/adr/0003-admin-stats-metrics.md`）：

- **趋势按自然日，不按滚动窗口**：图上要按天对齐刻度，所以窗口是「今天往前 `days-1` 天 + 今天」，
  从第一天 00:00 起算。`counts.recent` 仍是滚动 7×24h，两个口径并存，别合并。
- **不做看板可见性过滤**：管理员恒可，隐藏看板下的反馈同样计入四块数据。统计页的意义就是全量；
  若在这里接 `board_view_condition`，总数会随阈值变动而变，管理员反而看不全。
- 分类分布、看板分布与 `requirements` 是**全量口径**，不随 `days` 变化（趋势、活跃用户与 `counts.recent` 才随窗口走）。
  其中分类分布**随 `board` 变**、看板分布与需求项不随 —— 窗口与看板是两个正交的筛选维度。
- **`board` 筛选的是「反馈口径」整组**：`counts` 的前四项、`series`、`category_breakdown` 都只看所选看板。
  理由很实际——指标卡的「近 7 天新增」与趋势的「共 N 条」本质是同一个数，只筛一个会出现
  「卡片 11、曲线 3」这种自相矛盾的画面。
- **`active_user_series` / `top_users` / `requirements` / `board_breakdown` 仍是全站口径**：活跃用户是跨板块
  去重（看不出「这个看板有多少活跃人」），需求项不属任何看板，看板分布本身就是各看板对比
  （而且它是下拉的数据源）。这一组在页面上标「全站」。
- 未知 `board` **不报错**：按未筛处理并在响应里回显 `board: null`，前端据此把该参数从 URL 上摘掉
  （收藏链接里的看板被删后不该把整页打成错误态）。
- **活跃用户只算登录用户**：`posts.author_id` / `comments.author_id` / `votes.user_id` 三处合并去重，
  同一人当天发帖 + 评论 + 投票只算 1；匿名（`*_anonymous_token`）**单独成序列**，按 token 去重后
  计入 `counts.active_anonymous`，不混进 `active_users`。
  `active_user_series` 里 Top 5 用户各自一根柱，Top 5 之外的登录用户合并为 `other`，
  匿名是独立的一项——图与图例能对上。
- **需求项以「需求项」为单位**：`total` = 需求项总数，`open` = `status != completed`，
  `done` = `completed_at` 非空，`unassigned` = **未完成且一个人都没指派**，
  `completion_rate` = `done / total`（0..1，`total=0` 时为 0），
  `avg_days` = 已完成项的 `completed_at - coalesce(started_at, created_at)` 平均值
  （天，一位小数，无已完成项时为 `null`）。
  与反馈的 `category` **不做联动**：管理员在两边各自维护（见 `docs/adr/0004`）。

## 12. 端点一览

| 方法 | 路径 | 权限 |
|---|---|---|
| GET | `/health` | 公开 |
| GET | `/v1/boards`、`/v1/boards/{slug}` | 公开；只返回可查看的看板（否则 404），`permissions` 为两个阈值，`can_view` / `can_act` 按当前身份算 |
| GET | `/v1/boards/{slug}/posts` | 公开；不可查看的看板返回 404 |
| POST | `/v1/boards/{slug}/posts` | 看板 `permissions.act`；可带 `tags` / `contact`（联系方式仅作者与管理员可见） |
| GET | `/v1/dashboard` | 公开；首页聚合，一次返回 `counts` / `recent_posts` / `announcements` / `changelogs`，均按身份过滤不可查看看板 |
| GET | `/v1/site` | 公开；`{name, storage_prefix}`，前缀等于 `/<BASE_PATH>/<S3_BUCKET>` |
| GET | `/v1/admins` | 公开；`[{id, name}]`，编辑器 `@` 提及用，含数据库管理员与已注册的系统管理员，不含邮箱 |
| GET | `/v1/tags` | 公开；内置标签（`include_custom=true` 含用户标签，`board=<slug>` 限定计数范围） |
| GET | `/v1/admin/tags` | 管理员；全部标签与使用数 |
| GET | `/v1/admin/audit-logs` | 管理员；审计日志 |
| GET | `/v1/admin/stats` | 管理员；数据统计（`days` 只收 7 / 30 / 90，默认 30） |
| GET | `/v1/admin/users` | 管理员；用户目录（`q=` / `role=` 支持三值 / `before_id=`） |
| PATCH | `/v1/admin/users/{id}/role` | 系统管理员；`{role:"user"|"admin"}`，目标为系统管理员时 409 |
| GET | `/v1/admin/requirements` | 管理员；需求项列表（`status=` / `priority=` / `assignee=` / `is_public=` / `post=` / `q=` / `before=`） |
| POST / PATCH / DELETE | `/v1/admin/requirements[/{id}]` | 管理员；建 / 改 / 删需求项（请求体见 §10.1） |
| POST / PUT / DELETE | `/v1/admin/requirements/{id}/status|assignees|claim|posts` | 管理员；状态机 / 全量替换指派 / 认领退出 / 全量替换关联反馈 |
| GET | `/v1/roadmap`、`/v1/roadmap/{id}` | 公开；只含 `is_public` 的项，详情页关联反馈按身份过滤 |
| POST | `/v1/admin/uploads/cleanup` | 管理员；清理未引用上传对象 |
| POST | `/v1/admin/tags` | 管理员；新增内置标签 |
| DELETE | `/v1/admin/tags/{id}` | 管理员；删除标签并解除帖子关联 |
| GET | `/v1/posts` | 公开；全部可查看看板聚合，支持 `board=`、`category=`（可重复，`unclassified` = 未分类）、`author=`、`sort=`、`q=`、`tag=`（可重复） |
| GET | `/v1/posts/authors` | 公开；作者候选（只统计可见看板）（显示名 + 匿名昵称 + `post_count`），支持 `board=` |
| GET | `/v1/admin/boards` | 管理员；与公开接口返回同一集合 |
| POST / PATCH / DELETE | `/v1/admin/boards[/{id}]` | 管理员；`permissions` 只合并传入的两个键，`act` 比 `view` 宽松时 422；非空看板默认 `409 BOARD_NOT_EMPTY`，带 `force=true` 级联删除 |
| GET | `/v1/posts/{id}` | 公开（返回 `category` / `status` / 时间线 / 相关需求项与能力位；不可查看的看板返回 404） |
| PATCH | `/v1/posts/{id}` | 作者（登录或匿名 cookie） / 管理员；可改 `title` / `content` / `tags` / `contact` / `board_slug`（匿名作者不能迁看板） |
| DELETE | `/v1/posts/{id}` | 管理员；级联删除评论、投票与标签关联 |
| PATCH | `/v1/posts/{id}/category` | 管理员；`{category: <值>|null}`，`status` 由它派生 |
| POST | `/v1/posts/{id}/close` | 登录作者；单向关闭（重复关闭 409 `POST_ALREADY_CLOSED`） |
| POST | `/v1/posts/{id}/reopen` | 管理员；清除作者关闭（终态分类需另改分类） |
| POST / DELETE | `/v1/posts/{id}/vote` | 看板 `permissions.act` |
| GET | `/v1/posts/{id}/comments` | 公开；不可查看的看板返回 404 |
| POST | `/v1/posts/{id}/comments` | 匿名 / 登录；正文为 Tiptap JSON |
| DELETE | `/v1/posts/{id}/comments/{comment_id}` | 管理员；连子回复一并删除并修正 `comment_count` |
| POST | `/v1/uploads/presign` | 图片 / 视频：匿名 / 登录；更新日志 / 公告附件与 `requirement_image`：仅管理员 |
| GET | `/v1/changelogs`、`/v1/changelogs/{id}` | 公开；草稿仅管理员 |
| POST / PATCH / DELETE | `/v1/changelogs[/{id}]` | 管理员；请求可带 `attachments` |
| GET | `/v1/changelogs/{id}/attachments/{attachment_id}` | 公开（草稿仅管理员）；强制下载 |
| POST | `/v1/changelogs/{id}/publish`、`/unpublish` | 管理员 |
| GET | `/v1/announcements`、`/v1/announcements/{id}` | 公开；草稿仅管理员 |
| POST / PATCH / DELETE | `/v1/announcements[/{id}]` | 管理员 |
| POST | `/v1/announcements/{id}/publish`、`/unpublish` | 管理员 |
| POST | `/v1/announcements/{id}/pin`、`/unpin` | 管理员；置顶全局唯一 |
| GET | `/v1/announcements/{id}/attachments/{attachment_id}` | 公开（草稿仅管理员）；强制下载 |
| GET | `/sso/jwt?token=&return_to=` | 公开（产品侧跳转，失败降级匿名） |
| POST | `/sso/jwt` | 公开；`{token, return_to}` 换取会话，返回 `redirect_to` |
| GET | `/v1/auth/me`、`/capabilities` | 公开（按 cookie） |
| POST | `/v1/auth/refresh`、`/logout` | 公开（按 cookie） |
| POST | `/v1/auth/dev-login` | 仅 `ENVIRONMENT=development`；生产返回 404 |
| POST | `/v1/auth/admin-login` | 公开；`{email, password, name?}`，邮箱需命中 `ADMIN_EMAILS`、密码比对 `ADMIN_PASSWORD`；未配置时 404，失败 401 `INVALID_CREDENTIALS`，10 次 / 5 分钟 / IP 限流 |

完整请求/响应模型以运行中的 `/api/docs`（OpenAPI）为准。

## 13. 会话续期

access token 过期（默认 15 分钟）时，携带旧 access cookie 的响应会附加
`X-Session-Expired: 1`。前端收到后调用 `POST /v1/auth/refresh` 并重放原请求一次，
用户无感；刷新失败则降级匿名并显示登录入口。

SSO 登录时若匿名数据合并失败：不阻断登录，记录日志并保留匿名 cookie，
账号会话照常签发，便于后续重试。
