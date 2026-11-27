# 领域文档

技能在探索本仓库时如何消费领域文档。

## 探索之前先读

- 根目录 **`GLOSSARY.md`**（单 context 布局）
- **`docs/adr/`**：读与当前工作区域相关的 ADR

若这些文件不存在，**静默继续**：不要提示缺失，也不要主动建议先建。`/domain-modeling`
（经 `/grill-with-docs`、`/improve-codebase-architecture` 触达）会在术语或决策真正落定时
再惰性创建。

## 文件结构

单 context（本仓库当前布局）：

```text
/
├── GLOSSARY.md
├── docs/
│   ├── adr/
│   │   ├── 0001-....md
│   │   └── 0002-....md
│   └── agents/
├── backend/
└── frontend/
```

`/setup-matt-pocock-skills` 只在检测到 monorepo 信号（`pnpm-workspace.yaml`、`package.json`
的 `workspaces`、带独立 `src/` 的 `packages/*`）时才改用 `GLOSSARY-MAP.md` 多 context 布局；
本仓库没有这些信号，`backend/`、`frontend/` 是同一 context 的两侧。

## 使用术语表词汇

产出里命名领域概念时（issue 标题、重构提案、假设、测试名），用 `GLOSSARY.md` 里定义的词，
不要漂移到术语表明确回避的同义词。需要的概念尚未收录，说明要么在生造本项目不用的词，
要么是真缺口（留给 `/domain-modeling`）。

## 标记 ADR 冲突

产出与既有 ADR 矛盾时显式指出，不要静默覆盖：

> _与 ADR-0007 矛盾，但值得重开，因为……_
