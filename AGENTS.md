# AGENTS.md

本文件面向在本仓库工作的 AI / 自动化代理，适用于整个仓库。开始修改前先读本文件；
涉及具体接口、部署或 SSO 时，再读对应文档与代码。若本文件与代码不一致，以代码和实际脚本为准，
并顺手修正文档。

## 1. 项目概览

自托管的用户意见反馈系统，包含两大模块：

- **反馈（Post）**：看板、分类（`category`）与派生状态（`open/closed`）、作者关闭、富文本（图片 / MP4）、
  匿名或登录发布、投票、富文本三层评论。
- **需求项（Requirement）与公开路线图**：管理员从反馈提取 / 关联需求项，多人指派与认领；
  公开路线图只展示 `is_public` 的项。
- **更新日志（Changelog）**：管理员草稿 / 发布、富文本、任意类型附件下载。

产品面向 **PC Web**，不做移动端适配。单仓结构：

```text
backend/    FastAPI + SQLAlchemy 2.x async + Alembic + pytest
frontend/   Vite 8 + Vue 3.5 + TypeScript + Pinia + Tiptap + Vitest
deploy/     唯一配置来源 deploy/.env，Docker Compose 生产编排
docs/       实施方案、API、SSO、运维文档
```

生产拓扑：Caddy 在 frontend 容器内同域提供 SPA，并反代 `/api/*` 到 backend、
`/storage/*` 到 RustFS；Postgres、RustFS、backend 不直接暴露公网。

## 2. 工具链基线

- Python **3.12**（`>=3.12,<3.13`），依赖与虚拟环境用 **uv** 管理。
- Node **24**，包管理器 **pnpm 11**，锁文件为 `frontend/pnpm-lock.yaml`。
- 前端格式化和静态检查统一用 **OXC**：`oxfmt` + `oxlint`，不要引入 ESLint / Prettier。
- 后端检查与格式化统一用 **ruff**（`ruff check` + `ruff format`，line-length 88），
  配置在同目录 `pyproject.toml` 的 `[tool.ruff]`；测试用 pytest（async mode）。
- 配置只来自环境变量与仓库根 `deploy/.env`，**不存在 `backend/.env`**。

## 3. 常用命令

### 本地准备

```bash
cp deploy/.env.example deploy/.env
# 本地开发改 ENVIRONMENT=development、DATABASE_URL=sqlite+aiosqlite:///./feedback.db、
# PUBLIC_ORIGIN=http://127.0.0.1:5173，再填 S3_ACCESS_KEY / S3_SECRET_KEY
```

### 后端

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m scripts.bootstrap_storage   # 初始化 RustFS bucket，首次或换环境时
uv run uvicorn app.main:app --reload --port 8000
```

- 健康检查：`http://127.0.0.1:8000/api/health`
- OpenAPI：`http://127.0.0.1:8000/api/docs`
- 种子数据：`uv run python -m scripts.seed_dev`（`--reset` 清空业务表）

### 前端

```bash
cd frontend
pnpm install
pnpm dev          # http://127.0.0.1:5173
```

`/api` 代理到 `127.0.0.1:8000`，`/storage` 代理到 `127.0.0.1:9000`；
`/storage` 不重写路径、透传 Host 与 Range，签名相关行为不要改。

### 测试与检查

```bash
# 后端（不依赖 Postgres / RustFS / 本地服务）
cd backend
uv run ruff check .
uv run ruff format --check .
uv run pytest -q

# 前端
cd frontend
pnpm test
pnpm lint
pnpm format:check
pnpm build
```

Windows PowerShell 下设置临时环境变量用 `$env:NAME="value"`。后端测试开启了
`filterwarnings = ["error::DeprecationWarning"]`，不要在测试里全局屏蔽警告。

## 4. 后端结构与约定

### 4.1 分层

```text
app/api/           路由与依赖装配（薄）
app/services/      业务规则、权限校验、事务提交、审计调用
app/repositories/  纯数据访问（SQLAlchemy 查询，不提交事务）
app/models/        ORM 模型
app/schemas/       Pydantic v2 请求 / 响应
app/core/          config / db / errors / pagination / identity / rate_limit / storage
alembic/           迁移环境与版本
scripts/           bootstrap_storage / seed_dev / cleanup_uploads
tests/             每个用例独立 SQLite 库，schema 由迁移链构建
```

规则：

- 路由只做参数解析、调用 service、组织响应；业务规则不要堆在路由里。
- Repository 不 `commit`；由 service 控制事务边界。现有代码中 service 在写操作末尾提交。
- 全链路 async；禁止在请求路径使用同步 SQLAlchemy Session。
- 业务异常统一抛 `AppException(status_code, code="STABLE_CODE", detail="...")`，
  不要抛裸 `HTTPException`。错误响应固定为 `{"detail": ..., "code": ...}`。
- 出参必须声明 Pydantic `response_model`；含时间字段的响应继承 `UTCModel`。
- 业务时间统一 UTC。数据库会话按 UTC 处理，SQLite 存 naive UTC，出参由
  `schemas/common.py` 补上 UTC 时区，不要让前端按本地时间猜测。
- 列表分页使用 keyset cursor（`limit + 1` 判断 `next_cursor`）。切换排序、筛选或搜索时
  必须丢弃旧游标；无效游标返回 400 `INVALID_CURSOR`。
- 权限必须在服务端校验，不能只靠前端隐藏入口。管理员接口使用 `AdminUserDep`；
  `/admin/*` 页面守卫对非管理员返回 404，是前端的产品选择，不是 API 授权依据。

### 4.2 配置

- 配置字段集中在 `app/core/config.py` 的 `Settings`，读取 `deploy/.env`。
- 新增配置时同步更新 `deploy/.env.example`（按子服务分组，模板值为生产值），
  并在 `docs/deploy.md` 或相关文档说明。
- `ENVIRONMENT=production` 会强制校验 Postgres、SSO、session、RustFS 配置；
  不要绕过该校验，也不要把开发默认值带进生产。
- 密钥、token、cookie 值不得写入日志、提交记录或前端产物。
- SSO 新代码优先使用 `POST /api/sso/jwt`，避免 token 进入 URL。

### 4.3 数据库与迁移

- **Alembic 是 schema 唯一权威，禁止 `create_all`，禁止启动时自动建表。**
- 修改模型后生成迁移，保持数字前缀命名（当前 head 为 `0017_timeline_status_check`）：

```bash
cd backend
uv run alembic revision --autogenerate --rev-id 0007_<snake_case_name> -m "describe change"
uv run alembic upgrade head
uv run alembic check
```

- 新迁移必须实现可用的 `downgrade()`。在临时库验证 `upgrade head → downgrade base → upgrade head`，
  不要对开发库直接执行 `downgrade base`。
- 使用方言感知类型（`sa.Uuid()`、`DateTime(timezone=True)`、`sa.JSON`），
  部分索引显式提供 `sqlite_where` / `postgresql_where`。
- 模型遵循已有命名约定；新表需明确外键 `ondelete`（如附件 CASCADE，上传对象 RESTRICT）。
- 不引入 `PostRevision` / `ChangelogRevision`；编辑即覆盖。

### 4.4 上传、附件与安全

- 上传走 `POST /api/v1/uploads/presign` + 浏览器直传 RustFS，不让文件流经 backend。
  `object_key` 由服务端生成，presign 时写入 `uploads` 归属记录。
- 富文本只允许白名单节点；`image` / `video` 的 `src` 必须对应当前身份的 Upload，
  且 purpose / content-type 匹配。编辑器里只存 object key。
- 更新日志附件：
  - purpose 为 `changelog_attachment`，**仅管理员**可 presign，不限制 content-type；
  - 存储用 `application/octet-stream`，元数据记录原文件名 / 类型 / 大小；
  - 每条最多 10 个，单文件不超过 `UPLOAD_MAX_BYTES`；
  - 下载走 `GET /api/v1/changelogs/{id}/attachments/{attachment_id}`，强制
    `Content-Disposition: attachment` 与 `nosniff`；
  - 草稿附件仅管理员可下载；公开详情不返回 `object_key`。
- 上传清理只删除超过保留期且未被反馈 / 评论 / 更新日志 / 公告富文本或附件表引用的对象；
  新增引用方式时必须同步更新 `services/upload_cleanup.py`。
- 安全响应头、CORS 白名单、HttpOnly cookie、限流（数据库固定窗口）不要弱化。
- 管理写操作应写审计日志（actor 邮箱快照、IP、target、detail）；审计失败不阻塞主流程。

## 5. 前端结构与约定

### 5.1 分层与数据流

- 页面在 `src/views/`，通用组件在 `src/components/`，组合式逻辑在 `src/composables/`。
- 统一通过 `src/api/client.ts` 发请求；它负责 `{detail, code}` 错误、204、以及
  `X-Session-Expired` 的单次 refresh 重放。不要在页面里另写裸 `fetch('/api/...')`。
  唯一例外是按 presign ticket 直传对象存储。
- 接口类型集中在 `src/api/types.ts`；不要从后端 OpenAPI 自动生成并入库。
- 认证状态在 Pinia `stores/auth`；会话凭证是 HttpOnly cookie，不要写入 localStorage。
- 富文本只按白名单渲染，**禁止 `v-html`**；未知节点只渲染子节点。
- 媒体 JSON 只存 object key，展示统一经 `storageUrl()` 拼前缀；前缀来自 `GET /v1/site` 的
  `storage_prefix`（等于 `/S3_BUCKET`，默认 `/storage`），Caddy 反代同一路径。
- 图标统一 `@tabler/icons-vue`；字体自托管（`@fontsource*`），**不引入 Google Fonts**。
  图表色板用 `style.css` 的 `--chart-1..5`（浅色 / `.dark` 各一套），不在业务里另起色值。
- 首期不引入 TanStack Query；页面 `setup` 中直接调用 `api/`。

### 5.2 UI 与样式

- 交互控件优先用 `src/components/ui/`（shadcn-vue 生成，reka-ui + Tailwind，风格为
  `reka-mira`）。这套组件按自身规格出高密度控件与 `text-xs` 级字号，**不套用旧的三档字号
  与 `--control-height` 约定**；用 `shadcn-vue` CLI 重新拉取后保持其默认尺寸，不要为了
  「统一」去改生成文件的 size / font-size。
- `src/components/ui/**` 视为**生成产物**：不在里面写业务改动，也不要手改；被拉取覆盖是常态。
  - `oxlint` 不检查该目录（`.oxlintrc.json` 的 `ignorePatterns`），`oxfmt` **照常**格式化它。
  - 与仓库规则冲突的少量改动走 `frontend/scripts/patch-shadcn-ui.mjs`（`pnpm ui:patch`，
    幂等、找不到目标文本就报错退出）。重新拉取组件后跑一次，改这个脚本而不是改组件。
  - `components.json` **不要配 `font` / `fontHeading`**：`shadcn-vue add` 会按它往
    `style.css` 注入指向外部字体服务的 `@import`。`tests/style.spec.ts` 有守卫。
  - registry 模板里的类名（如 `EmptyTitle` 的 `cn-font-heading`）由 `style.css` 的
    `@utility` 提供，不要为了消一个 no-op 类名去改组件文件。
- 旧页面（`src/styles/*.css` + 手写 class）继续用 `--fs-display/--fs-body/--fs-caption`
  与 `--control-height/--control-height-sm`，`styles/typography.css` 仍然是它们的字号归宿。
- 颜色只有一个真源：`src/style.css` 的 `:root` 里那组 shadcn 语义变量
  （`--background/--foreground/--card/--primary/--border/--input/--ring/--radius` …）。
  旧样式改用别名 `--bg/--surface/--surface-muted/--text/--text-muted/--brand/--brand-soft/
  --line/--line-strong`，**不要在别处就地重定义这些变量**；深色取值写在同一文件的
  `.dark` 块里。
- 新组件样式优先写成 Tailwind 工具类，颜色 / 圆角用 `@theme` 暴露的语义 token
  （`bg-background`、`text-muted-foreground`、`bg-accent`、`text-accent-foreground`、
  `border-border`、`rounded-lg` 等），**不要为新组件往 `src/styles/*.css` 或 `style.css`
  追加新规则**。只有旧页面继续在原 CSS 文件里维护；确需复用旧 class 时直接复用，不要复制一份。
  唯一例外：页面级覆盖式滚动条（`overlayscrollbars`）的库 CSS 与主题变量集中在
  `src/styles/scrollbars.css`，主题里只许引用 token（`var(--line-strong)` / `var(--text-subtle)`），
  不许写字面量颜色；主题类名必须与 `main.ts` 的 `scrollbars.theme` 一致。
- 破坏性操作（删除 / 关闭）用 `useConfirm()` + `ConfirmDialog`，不要再用 `window.confirm`。
- 按钮统一用 `@/components/ui/button`：尺寸用 `size="lg"`（32px），旧的 `.button`
  系列 class 已删除；需要按钮外观的链接用 `buttonVariants({ variant, size })` 作 `:class`
  并同时加 `data-slot="button"`（布局选择器靠它）。
  本地改动（重新拉取组件后需保留，已收录进 `pnpm ui:patch`）：
  base 不再带`border-transparent`，而是下放到 default / secondary / ghost / destructive / link 各
  variant——否则它会在生成的 CSS 里排在 `border-border` 之后，把 `outline` 的边框颜色盖掉；
  此外 `ghost` 的 `border-transparent` 换成淡边框`border-border/70`——它原本只有 hover 背景，
  静止状态与正文一模一样，「加载更多」「取消」这类按钮看上去不像能点。
- 下拉用 `@/components/ui/select`，不要用原生 `<select>`；筛选项的「全部」用 `'all'` 哨兵值
  （reka 不允许 `<SelectItem value="">`），取接口参数时再转成 `null`。
  `ui/select/` 有三个本地改动，重新拉取组件后必须保留（前两个已收录进 `pnpm ui:patch`）：
  `SelectContent` 默认 `position: 'popper'`（`item-aligned` 会盖在触发器上）和
  `bodyLock: false`（否则弹层会把
  `body` 设成 `overflow: hidden`，页面 scrollbar 消失）；`SelectTrigger` 的字号按富文本
  编辑器（16px）对齐：默认档是 `h-10 text-base`（40px 表单尺寸），32px 密集行用
  `size="sm"`（`h-8 text-xs`）。别用 `class="h-8"` 改高度——组件自带的
  `data-[size=*]:h-*` 选择器权重更高，会把它压掉。
- 多选下拉用 `@/components/FilterCombobox`（reka `Combobox` 的 `multiple`）：触发器是
  `size="lg"` 的 outline Button，文案为「状态 · 2」，选中项本身就带 ✕ 清除。注意三点：
  `ComboboxTrigger` 默认 `tabindex="-1"`（reka 假设输入框在外侧），必须显式传 `tabindex="0"`
  才能键盘打开；reka-ui 2.x 没有 `ComboboxList`，列表直接放进 `ComboboxViewport`；
  搜索输入框放在弹层内，靠 `ComboboxRoot` 自带的过滤，不要另写一份筛选逻辑。
- 表单控件：单行输入用 `@/components/ui/input`（不要再用 `.field-input`，该 class 已删），
  字号与 `SelectTrigger` 一致——默认 `h-10 text-base`（40px / 16px，对齐富文本编辑器），
  32px 密集行（列表筛选栏、管理页工具栏）用 `size="sm"`（`h-8 text-xs`）。
  `textarea` 与 `checkbox` 尚未迁移（仍是 `.field-textarea` / `.login-token` 与原生 checkbox）。
- 已确认的布局约定：
  - 列表筛选栏为两行（`.filter-bar`）：第一行搜索框 + 搜索按钮（32px），第二行左对齐
    状态 / 标签多选、右对齐用户下拉 + 排序 Select，最右是「重置」（仅在有筛选时出现）；
  - 保持统一页面宽度与 `scrollbar-gutter: stable`，避免长短页切换时跳动；
  - 管理页是**单页多页签**（`/admin` → 看板 / 标签 / 用户 / 路线图，
    `views/AdminView.vue` 只放标题与页签，各页签仍走子路由 `/admin/boards` 等，
    保证地址可收藏、守卫在父路由上）；不要再把这几个入口拆回独立导航项；
  - 需求项的新建 / 编辑是**弹窗**（`components/RequirementEditorDialog.vue`），
    `/admin/roadmap/new` 与 `/admin/roadmap/:id` 只当开关：路由命中就开窗、关窗就回到
    `/admin/roadmap`。不要恢复成独立编辑页；公开路线图复用同一张弹窗（仅管理员可见）。
    弹窗挂载时可能已经是 `open=true`（深链接直开），加载逻辑必须 `watch(open, …, { immediate: true })`。
  - **不要重新引入全站页脚**（站点底部品牌 / 版权条）；帖子详情的操作区
    `post-detail-foot` 不在此列。
- 桌面端优先，不新增移动端断点或触屏交互。
- 深色模式：`useDark()`（VueUse）切 `html.dark`，默认跟随系统、手动切换记在 localStorage；
  新增颜色走上面的 CSS 变量，不要在 `.dark` 之外再写一套。

### 5.3 前端测试

- Vitest + jsdom + `@vue/test-utils`，不依赖浏览器、后端或 RustFS。
- 测试放 `frontend/tests/`，命名 `*.spec.ts`。
- 纯函数（筛选参数、日期、格式、审计动作）优先单测；组件测试覆盖首屏加载、
  路由写入和关键交互。真实 presign / TLS / Range 由部署验收或后端集成测试覆盖。

## 6. 完成标准

按改动类型至少执行：

| 改动 | 必跑 |
|---|---|
| 后端逻辑 / API | `uv run ruff check .` + `uv run ruff format --check .` + `uv run pytest -q` |
| 后端模型 / 迁移 | 上述 + `uv run alembic upgrade head` + `uv run alembic check` |
| 前端 TS / Vue / 样式 | `pnpm test` + `pnpm lint` + `pnpm format:check` + `pnpm build` |
| 接口契约 | 后端测试 + 更新 `docs/api.md` 与 `frontend/src/api/types.ts` |
| 配置项 | 两份 env example + 相关文档 |
| 部署 / Docker | `docker compose config --quiet`（在 `deploy/`，使用生产模板） |

补充要求：

- 修 bug 时加回归测试，测试要能在旧实现上失败。
- 不要为了让测试通过而删除断言、放宽安全校验或跳过迁移。
- 改动涉及多个模块时，前后端测试都要跑；不要只跑单个测试就宣布完成。
- 前端构建包含 `vue-tsc -b`，类型错误必须修复，不能用 `any` / `@ts-ignore` 掩盖。

## 7. CI、发布与版本

- **普通 push 到 `main` 不触发 GitHub Actions。** push 事件中只有推送 `v*` tag 才运行测试
  并构建镜像；PR 仍会按 path filter 运行测试，但不构建镜像。
- 发布流程（仅在用户明确要求发布时执行）：
  1. 同步版本号：`backend/pyproject.toml`、`backend/app/core/config.py:app_version`、
     `frontend/package.json`；
  2. 提交；
  3. 打 tag 并推送：`git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`。
- 稳定 tag 生成 `X.Y.Z`、`X.Y`、`sha-<commit>` 和 `latest`；预发布 tag 不更新 `latest`。
  镜像为多架构（`linux/amd64` + `linux/arm64`），构建后两个架构的 `.tar.gz` 会自动附到同名
  GitHub Release（不存在则创建）。
- GHCR 镜像名必须全小写（workflow 已处理）。
- 版本或 tag 未获明确要求时，不要自行打 tag、推送镜像或修改 `latest`。
- 依赖变更必须同时提交锁文件：后端 `uv.lock`，前端 `pnpm-lock.yaml`。
  使用 `uv add` / `uv remove` 与 `pnpm add` / `pnpm remove`，不要手改锁文件。

## 8. 文档与协作

- 根 `README.md`：项目入口、本地开发、接口摘要、阶段状态。
- `docs/api.md`：接口契约、权限矩阵、状态机。改 API 必须同步。
- `docs/deploy.md`：部署步骤、环境变量逐项说明与验收清单。改部署或配置项必须同步。
- `docs/ops.md`：部署后的运维（备份恢复、密钥轮换、清理、回滚）。
- `docs/sso.md`：SSO 对接与密钥轮换。
- `docs/实施方案.md`：早期设计稿，部分工具 / 目录设想未落地（例如其中的
  pre-commit、mypy、eslint/prettier、`features/` 分层）。**以代码、`pyproject.toml`、
  `package.json` 和实际脚本为准**，不要把设计稿当成现状。
- 提交信息沿用现有风格：`feat:` / `fix:` / `chore:` / `ci:` / `style:` + 简短中文描述。
- 不提交 `deploy/.env`、数据库文件、`.dev-storage/`、`.scratch/`、`node_modules/`、`dist/`。
- 未获明确要求时不要 commit、push 或创建 tag；完成改动后报告改了哪些文件、
  执行了哪些验证、还有哪些未验证项。

## Agent skills

### Issue tracker

问题与 spec 以本地 markdown 存放在 `.scratch/<feature>/`，不入库、不公开。见
`docs/agents/issue-tracker.md`。

### Triage labels

沿用默认五个分诊状态，写作 issue 文件顶部的 `Status:` 行。见 `docs/agents/triage-labels.md`。

### Domain docs

单 context：根 `GLOSSARY.md` + `docs/adr/`。见 `docs/agents/domain.md`。
