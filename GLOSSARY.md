# 术语表

本项目（自托管用户反馈系统）里反复出现、且容易混淆的词。新增术语前先确认它不是既有词的
同义词，也不是临时造的词。

## 身份

**匿名身份（anonymous identity）**
首次写操作（发帖 / 投票 / 评论 / 上传）时由服务端签发的 HMAC 签名 cookie
（`feedback_anonymous`，HttpOnly）。它是浏览器侧「我是同一个访客」的凭据，
可用于投票归属、发帖归属、编辑自己匿名帖，以及登录时认领匿名数据。
不等同于「未登录用户」——未登录且从未写过东西的访客**没有**匿名身份。
不用于状态流转与看板迁移。

**匿名帖**
`author_id IS NULL` 的反馈。发布时的匿名身份 token 记在 `posts.anonymous_token`。
展示上必须与登录作者的反馈区分（`is_anonymous`），并同时标注「匿名」。
登录后会被 `merge_anonymous_identity` 认领，`author_id` 落库、`anonymous_token` 清空，
此后不再是匿名帖。

**系统管理员 / 管理员**
系统管理员只由 `ADMIN_EMAILS` 在请求时派生、不落库；管理员是 `users.role='admin'`。
两者都满足 `is_admin`，但只有系统管理员能授予 / 撤销管理员。

## 内容

**看板权限（board permissions）**
一个看板给 `post` / `vote` / `comment` 三个能力各配一个**最低角色阈值**，
存在 `boards.permissions` 单列 JSON 里：`{"post": "anonymous", "vote": "user", ...}`。
阈值只取 `anonymous < user < admin`，因此「匿名能做 ⇒ 登录用户能做 ⇒ 管理员能做」
是序本身的结构，不需要额外校验；**管理员恒可**，没有比 `admin` 更高的档。
阈值只约束新增动作，不影响编辑已有内容。

**联系方式（contact）**
反馈上的一个可选纯文本字段（≤200 字符，办公电话 / 联系人等，无格式校验）。
它的可见范围是**作者本人 + 管理员**：作者靠登录身份或匿名 cookie 证明归属，
其他人（包括其他登录用户）拿到的 `contact` 恒为 `null`。它不进列表 / 筛选响应，
也不写进审计日志明文（只记 `contact_changed` 布尔）。
