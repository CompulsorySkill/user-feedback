/** 看板能力 → 所需的最低角色。管理员恒可，因此没有比 admin 更高的档。 */
export type BoardRole = 'anonymous' | 'user' | 'admin';

export type BoardCapability = 'view' | 'act';

export type BoardPermissions = Record<BoardCapability, BoardRole>;

export interface Board {
  id: number;
  slug: string;
  name: string;
  description: string | null;
  /** 看板配置的阈值（与看者无关）。 */
  permissions: BoardPermissions;
  /** 服务端按当前身份算好的能力位，只用于入口显隐。 */
  can_view: boolean;
  can_act: boolean;
  post_count: number;
  created_at: string;
}

export interface BoardInput {
  slug: string;
  name: string;
  description: string | null;
  permissions: BoardPermissions;
}

export interface BoardRef {
  id: number;
  slug: string;
  name: string;
}

export type PostStatus = 'open' | 'planned' | 'in_progress' | 'completed' | 'closed';

export interface TagRef {
  id: number;
  name: string;
  is_builtin: boolean;
}

export interface TagSummary extends TagRef {
  post_count: number;
}

/** 筛选器作者候选：登录作者显示名或匿名昵称。 */
export interface AuthorFacet {
  name: string;
  post_count: number;
}

export interface PostSummary {
  id: string;
  board_slug: string;
  board_name: string;
  title: string;
  excerpt: string;
  status: PostStatus;
  vote_count: number;
  comment_count: number;
  author_name: string | null;
  anonymous_name: string | null;
  is_anonymous: boolean;
  created_at: string;
  updated_at: string;
  tags: TagRef[];
}

export interface ClientEnvironment {
  user_agent?: string | null;
  platform?: string | null;
  language?: string | null;
  viewport?: string | null;
  timezone?: string | null;
}

export type PostTimelineEventType =
  | 'created'
  | 'status_changed'
  | 'task_accepted'
  | 'task_completed'
  | 'edited';

export interface PostTimelineEvent {
  id: number;
  event_type: PostTimelineEventType;
  from_status: PostStatus | null;
  to_status: PostStatus | null;
  actor_name: string | null;
  created_at: string;
}

export interface PostTaskInfo {
  assignee_id: number | null;
  assignee_name: string;
  accepted_at: string;
  completed_at: string | null;
}

export interface PostDetail extends PostSummary {
  board: BoardRef;
  content: import('@/types/content').JSONContent;
  environment: ClientEnvironment | null;
  /**
   * 可选的联系方式。服务端只在查看者是作者本人（含匿名 cookie 持有者）
   * 或管理员时返回，其他人恒为 null——字段有值即代表「我能看」。
   */
  contact: string | null;
  /** 服务端算好的能力位：前端只用于入口显隐，权限判定仍以接口为准。 */
  can_edit: boolean;
  can_close: boolean;
  /** 看板层面的许可；按钮仍需自己判断反馈是否 `closed`。 */
  can_act: boolean;
  timeline: PostTimelineEvent[];
  task: PostTaskInfo | null;
  can_accept_task: boolean;
  can_complete_task: boolean;
  /** 同看板更早 / 更晚的各 5 条，均按时间正序。 */
  previous: PostNeighbor[];
  next: PostNeighbor[];
  /** 正文里 postRef 节点引用的其他反馈，按出现顺序。 */
  references: PostReference[];
}

export interface PostNeighbor {
  id: string;
  title: string;
  created_at: string;
}

export interface PostReference {
  id: string;
  title: string;
}

export interface ChangelogSummary {
  id: string;
  title: string;
  excerpt: string;
  is_published: boolean;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChangelogAttachment {
  id: number;
  object_key: string | null;
  filename: string;
  content_type: string;
  size: number;
  download_url: string;
}

export interface ChangelogAttachmentInput {
  object_key: string;
  filename: string;
}

export interface ChangelogDetail extends ChangelogSummary {
  content: import('@/types/content').JSONContent;
  attachments: ChangelogAttachment[];
}

export interface AnnouncementSummary {
  id: string;
  title: string;
  excerpt: string;
  is_published: boolean;
  is_pinned: boolean;
  published_at: string | null;
  author_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface AnnouncementAttachment {
  id: number;
  object_key: string | null;
  filename: string;
  content_type: string;
  size: number;
  download_url: string;
}

export interface AnnouncementDetail extends AnnouncementSummary {
  content: import('@/types/content').JSONContent;
  attachments: AnnouncementAttachment[];
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

/** 首页计数口径：未关闭 = status != closed；近 7 天 = 滚动 7×24h。 */
export interface DashboardCounts {
  posts: number;
  unclosed: number;
  recent: number;
  boards: number;
}

/** 首页单次拉取的聚合数据，字段随功能逐票扩展。 */
export interface DashboardSummary {
  counts: DashboardCounts;
  recent_posts: PostSummary[];
  announcements: AnnouncementSummary[];
  changelogs: ChangelogSummary[];
}

/** 管理端数据统计：管理员全量口径，不做看板可见性过滤。 */
export interface StatsCounts {
  posts: number;
  unclosed: number;
  closed: number;
  /** 滚动 7×24h，与首页 counts.recent 同口径，与 days 无关。 */
  recent: number;
  /** 窗口内活跃的登录用户数（发帖 / 评论 / 投票任一）。 */
  active_users: number;
  /** 窗口内活跃的匿名设备数（按 token 去重），单独计数、不计入 active_users。 */
  active_anonymous: number;
  tasks_open: number;
  tasks_done: number;
}

export interface ActivePoint {
  date: string;
  /** 键为 u<user_id> / anonymous / other。 */
  counts: Record<string, number>;
}

export interface TaskDailyPoint {
  date: string;
  accepted: number;
  completed: number;
}

export interface AssigneeSlice {
  name: string;
  open: number;
  done: number;
}

export interface PostTrendPoint {
  /** YYYY-MM-DD，自然日（UTC），长度恒等于 days 且连续。 */
  date: string;
  count: number;
}

export interface StatusSlice {
  status: PostStatus;
  count: number;
}

export interface BoardSlice {
  slug: string;
  name: string;
  count: number;
}

/** 窗口内动作数最多的登录用户（Top 5）。 */
export interface ActiveUserSlice {
  user_id: number;
  name: string;
  /** 发帖 + 评论 + 投票。 */
  actions: number;
}

/** 任务以「反馈」为单位：post_tasks 每篇最多一行；pending 是「被 @ 但无人接受」。 */
export interface TaskStats {
  total: number;
  open: number;
  done: number;
  pending: number;
  /** 0..1，前端负责乘 100。 */
  completion_rate: number;
  /** 已完成任务的平均耗时（天），没有已完成任务时为 null。 */
  avg_days: number | null;
}

export type StatsWindow = 7 | 30 | 90;

/** 状态分布实际生效的看板筛选；未筛选（含请求了未知 slug）时为 null。 */
export interface StatsBoardRef {
  slug: string;
  name: string;
}

export interface StatsSummary {
  days: number;
  board: StatsBoardRef | null;
  counts: StatsCounts;
  series: PostTrendPoint[];
  /** 与 series 同长度、同样零填充；按人拆开。 */
  active_user_series: ActivePoint[];
  top_users: ActiveUserSlice[];
  tasks: TaskStats;
  task_series: TaskDailyPoint[];
  task_assignees: AssigneeSlice[];
  status_breakdown: StatusSlice[];
  board_breakdown: BoardSlice[];
}

/** 任务状态：没有 post_tasks 行 = pending，有行且未完成 = active。 */
export type TaskState = 'pending' | 'active' | 'done';

/** 任务面板范围：mine = 与我相关（被提及 / 我接下的），all = 全站任务。 */
export type TaskScope = 'mine' | 'all';

/** 管理员任务面板的一行：反馈 + 任务进度（全站视角下我没被提及，`mentioned_at` 为 null）。 */
export interface AdminTaskItem {
  post_id: string;
  title: string;
  board_slug: string;
  board_name: string;
  status: PostStatus;
  mentioned_at: string | null;
  task_state: TaskState;
  assignee_name: string | null;
  accepted_at: string | null;
  completed_at: string | null;
}

export interface AuditLogItem {
  id: number;
  actor_email: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown> | null;
  ip: string | null;
  created_at: string;
}

export interface AdminUserItem {
  id: number;
  email: string;
  display_name: string | null;
  role: 'user' | 'admin' | 'system_admin';
  /** 系统管理员由 ADMIN_EMAILS 指定，界面不可改。 */
  is_system_admin: boolean;
  sso_provider: string | null;
  post_count: number;
  comment_count: number;
  created_at: string;
}

export interface UploadCleanupResult {
  dry_run: boolean;
  grace_hours: number;
  scanned: number;
  referenced: number;
  deleted: number;
  failed: number;
  errors: string[];
}

export type UploadPurpose =
  | 'post_image'
  | 'post_video'
  | 'comment_image'
  | 'comment_video'
  | 'changelog_image'
  | 'changelog_video'
  | 'changelog_attachment'
  | 'announcement_image'
  | 'announcement_video'
  | 'announcement_attachment';

export interface UploadTicket {
  object_key: string;
  upload_url: string;
  method: 'PUT';
  expires_in: number;
  headers: Record<string, string>;
}

export interface VoteResult {
  voted: boolean;
  vote_count: number;
}

export interface PostCreateInput {
  title: string;
  content: import('@/types/content').JSONContent;
  anonymous_name?: string | null;
  /** 办公电话 / 联系人等，无格式要求；仅作者与管理员可见。 */
  contact?: string | null;
  environment?: ClientEnvironment | null;
  tags?: string[];
}

/** 公开的可 @ 提及管理员：只有 id 与展示名，不含邮箱。 */
export interface AdminMentionItem {
  id: number;
  name: string;
}
