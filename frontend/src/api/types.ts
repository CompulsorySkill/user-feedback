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

/** 活跃度：只表示「还要不要管」；由服务端按 category / 作者关闭派生。 */
export type PostStatus = 'open' | 'closed';

/** 处置分类；null 表示还没人看过这条反馈。 */
export type PostCategory =
  | 'backlog'
  | 'planned'
  | 'started'
  | 'completed'
  | 'not_planned'
  | 'duplicate';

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
  category: PostCategory | null;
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
  | 'category_changed'
  | 'closed_by_author'
  | 'reopened'
  | 'edited';

export interface PostTimelineEvent {
  id: number;
  event_type: PostTimelineEventType;
  /** 两列承载分类值（null = 未分类），列名沿用历史命名。 */
  from_status: PostCategory | null;
  to_status: PostCategory | null;
  actor_name: string | null;
  created_at: string;
}

/** 反馈详情里的「相关需求项」摘要。 */
export interface PostRequirementRef {
  id: string;
  title: string;
  status: RequirementStatus;
  priority: RequirementPriority;
  is_public: boolean;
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
  can_manage_category: boolean;
  can_manage_requirements: boolean;
  can_reopen: boolean;
  /** 作者主动关闭的时间；管理员把分类置为终态不会写它。 */
  closed_at: string | null;
  timeline: PostTimelineEvent[];
  /** 关联需求项：非管理员只拿到公开的那些。 */
  requirements: PostRequirementRef[];
  /** 正文里 postRef 节点引用的其他反馈，按出现顺序。 */
  references: PostReference[];
}

export interface PostReference {
  id: string;
  title: string;
}

/** 详情页左侧列表：当前反馈前后各至多 5 条，某侧不足时由另一侧补齐。 */
export interface PostNeighbors {
  previous: PostNeighbor[];
  next: PostNeighbor[];
}

export interface PostNeighbor {
  id: string;
  title: string;
  created_at: string;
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
  requirements_open: number;
  requirements_done: number;
}

export interface ActivePoint {
  date: string;
  /** 键为 u<user_id> / anonymous / other。 */
  counts: Record<string, number>;
}

export interface RequirementDailyPoint {
  date: string;
  created: number;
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

export interface CategorySlice {
  /** null = 未分类。 */
  category: PostCategory | null;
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

/** 需求项口径：与反馈的 category 不做联动。 */
export interface RequirementStats {
  total: number;
  open: number;
  done: number;
  /** 未完成且一个人都没指派。 */
  unassigned: number;
  /** 0..1，前端负责乘 100。 */
  completion_rate: number;
  /** 已完成项的平均耗时（天），没有已完成项时为 null。 */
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
  requirements: RequirementStats;
  requirement_series: RequirementDailyPoint[];
  requirement_assignees: AssigneeSlice[];
  category_breakdown: CategorySlice[];
  board_breakdown: BoardSlice[];
}

/** 需求项状态（路线图三栏）；完成是项级单一事实。 */
export type RequirementStatus = 'planned' | 'started' | 'completed';

/** 优先级三档，公开路线图也展示。 */
export type RequirementPriority = 'high' | 'medium' | 'low';

export interface RequirementAssignee {
  user_id: number;
  name: string;
}

/** 关联反馈的引用；任何接口都不带计数。 */
export interface RequirementPostRef {
  post_id: string;
  title: string;
  board_slug: string;
  board_name: string;
  category: PostCategory | null;
  status: PostStatus;
}

export interface RequirementLinkedPost extends RequirementPostRef {
  created_at: string;
}

/** 管理员列表 / 详情里的需求项。 */
export interface RequirementSummary {
  id: string;
  title: string;
  status: RequirementStatus;
  priority: RequirementPriority;
  is_public: boolean;
  assignees: RequirementAssignee[];
  post_count: number;
  started_at: string | null;
  completed_at: string | null;
  completed_by_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface RequirementDetail extends RequirementSummary {
  content: import('@/types/content').JSONContent | null;
  posts: RequirementLinkedPost[];
}

export interface RequirementCreateInput {
  title: string;
  content?: import('@/types/content').JSONContent | null;
  priority?: RequirementPriority;
  is_public?: boolean;
  assignee_ids?: number[];
  post_ids?: string[];
}

export interface RequirementUpdateInput {
  title?: string;
  content?: import('@/types/content').JSONContent | null;
  priority?: RequirementPriority;
  is_public?: boolean;
}

export interface RequirementAssigneesInput {
  user_ids: number[];
}

/** 公开路线图的卡片：没有计数，指派人只给展示名。 */
export interface RoadmapItem {
  id: string;
  title: string;
  status: RequirementStatus;
  priority: RequirementPriority;
  assignees: string[];
  /** 当前身份是否已认领；匿名与未认领都是 false。 */
  assigned_to_me: boolean;
  updated_at: string;
}

export interface RoadmapResponse {
  planned: RoadmapItem[];
  started: RoadmapItem[];
  completed: RoadmapItem[];
  completed_next_cursor: string | null;
}

export interface RoadmapDetail extends RoadmapItem {
  content: import('@/types/content').JSONContent | null;
  related_posts: RequirementPostRef[];
  related_next_cursor: string | null;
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
  | 'announcement_attachment'
  | 'requirement_image';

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
