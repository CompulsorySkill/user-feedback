# 分诊状态词汇

技能用五个规范状态名描述分诊；本地 markdown tracker 里，它们是 issue 文件顶部的 `Status:` 行，
不是远程标签。

| 规范状态名         | 本仓库写法                 | 含义                          |
| ------------------ | -------------------------- | ----------------------------- |
| `needs-triage`     | `Status: needs-triage`     | 待维护者评估                  |
| `needs-info`       | `Status: needs-info`       | 等待补充信息                  |
| `ready-for-agent`  | `Status: ready-for-agent`  | 描述完备，可交给 agent 直接做 |
| `ready-for-human`  | `Status: ready-for-human`  | 需要人来实现                  |
| `wontfix`          | `Status: wontfix`          | 不做                          |

两个分类角色同样写成文件顶部的行：`Category: bug`、`Category: enhancement`。

技能提到某个角色（例如「打上 ready-for-agent」）时，写成上表对应的行；每个已分诊的 issue
应恰好有一个分类行和一个状态行。状态冲突时先报告，不要自行覆盖。
