# Issue tracker：本地 Markdown

本仓库的 issue 与 spec 以 markdown 文件形式存放在 `.scratch/`，只留在本地，不公开、不入库。
提交来源基本是自己，没有外部渠道，因此不需要 `gh issue` 之类的远程流程。

## 约定

- 一个特性一个目录：`.scratch/<feature-slug>/`
- spec：`.scratch/<feature-slug>/spec.md`
- 实施 issue：一个工单一个文件 `.scratch/<feature-slug>/issues/<NN>-<slug>.md`，从 `01` 编号，
  不要合并成单个 tickets 文件
- 分诊状态写在每个 issue 文件顶部的 `Status:` 行（状态字符串见 `docs/agents/triage-labels.md`）
- 评论与讨论追加到文件末尾的 `## Comments` 标题下

## 本地性

`.scratch/` 已写入 `.gitignore`，不随仓库公开。不要把其中的内容粘贴进提交信息、issue 或 PR；
需要长期留存的结论写进 `docs/` 或 `GLOSSARY.md`。

## 当技能说「发布到 issue tracker」

在 `.scratch/<feature-slug>/` 下新建文件（必要时创建目录）。

## 当技能说「读取相关工单」

读取对应路径的文件。用户通常直接给出路径或编号（编号即文件名前缀 `NN`）。

## Wayfinding 操作

供 `/wayfinder` 使用。**map** 是一个文件，每个工单一个子文件。

- **Map**：`.scratch/<effort>/map.md`，承载 Notes / Decisions-so-far / Fog 正文。
- **子工单**：`.scratch/<effort>/issues/NN-<slug>.md`，从 `01` 编号，正文写要回答的问题。
  `Type:` 行记录类型（`research` / `prototype` / `grilling` / `task`），`Status:` 行记录
  `claimed` / `resolved`。
- **阻塞**：顶部 `Blocked by: NN, NN` 行；所列文件全部为 `resolved` 时解除。
- **Frontier**：扫描 `.scratch/<effort>/issues/`，取未完成、未被阻塞、未被认领的文件，
  编号最小者优先。
- **认领**：改动任何东西之前先写 `Status: claimed` 并保存。
- **解决**：在 `## Answer` 标题下追加答案，置 `Status: resolved`，再把上下文指针（要点 + 链接）
  追加到 `map.md` 的 Decisions-so-far。
