# ADR-0001：匿名 cookie 可以作为匿名帖的编辑凭据

状态：已接受
日期：2026-11-27

## 背景

匿名发帖从第一版就存在：发帖时把 `secrets.token_urlsafe(32)` 写进 `posts.anonymous_token`，
同一枚 token 由 `ensure_anonymous_identity` 以 HMAC 签名 + HttpOnly cookie 发给浏览器。
它当时只用于两件事：投票归属，以及 SSO 登录时由 `merge_anonymous_identity` 把匿名帖
与匿名票认领到账号下。

编辑则完全不认它。`PostService.update` 只放行「登录作者或管理员」，
`change_status` 里还留着一句判断：

> 匿名 Post 无作者身份，匿名 cookie 不作为授权依据。

结果是：匿名发帖的人**永远改不了自己刚发的内容**，只能改用账号重发一条；
而这枚 cookie 明明已经在做「证明这些匿名数据属于我」的工作。

## 决策

匿名 cookie 可以证明「这条匿名帖是我发的」，因此**可以**用于编辑授权：

- 命中条件是 `posts.anonymous_token` 与 cookie token 的常量时间比对，且 `author_id IS NULL`；
- 它**不**扩展到状态流转：匿名作者仍然不能关闭、重开自己的反馈；
- 它**不**扩展到看板迁移：匿名作者只能改 `title` / `content` / `tags`；
- 登录后 `merge_anonymous_identity` 会把 `anonymous_token` 换成 `author_id`，
  旧 cookie 随即失效，编辑权自然收敛到账号。

同时把 `PostDetail.is_author` 换成 `can_edit` / `can_close` 两个服务端能力位，
让「我是谁」不再被当成「我能做什么」——正是这个混淆把匿名作者挡在了门外。

## 取舍

- **cookie 过期即失去编辑权**（`ANONYMOUS_COOKIE_MAX_AGE`，默认 30 天）。接受：想长期维护的发布者
  本来就会被引导去登录，登录即认领历史匿名帖。
- **匿名 cookie 变成了一种持有型凭据**。它的强度来自 HMAC 签名 + HttpOnly + 服务端比对，
  不是来自「匿名」这个身份本身；只要它不能被第三方读取或伪造，授权边界就是清楚的。
  代价是：清空浏览器 cookie 等于交出编辑权，没有任何找回路径——这一点必须在文档里说清。
- **不引入独立的 edit token**。第二套凭据会带来第二套生命周期与第二套泄露面，
  而现有 cookie 已经在承担同类职责。

## 影响

- `update()` 与 `get()` 共用 `_is_post_owner` / `_can_edit` / `_can_close`，
  权限判定只有一个真源，杜绝「接口放开、按钮没跟上」这类漂移。
- 每次确有字段变化的编辑写一条 `edited` 时间线事件，读侧能看见「内容被改过」。
- `PATCH` 新增 `post_edit` 限流（600 秒 20 次），因为这是一条新暴露的匿名写路径。
