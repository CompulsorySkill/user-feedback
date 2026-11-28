import { api } from './client';
import type { AdminTaskItem, Page, TaskScope, TaskState } from './types';

export interface AdminTaskQuery {
  limit?: number;
  before?: string | null;
  taskState?: TaskState | null;
  board?: string | null;
  /** mine（默认）= 与我相关（被提及 / 我接下的），all = 全站任务。 */
  scope?: TaskScope;
  /** 默认只看未关闭的反馈。 */
  includeClosed?: boolean;
}

/** 管理员任务面板：默认只看与我相关且未关闭的反馈。 */
export function listAdminTasks(query: AdminTaskQuery = {}): Promise<Page<AdminTaskItem>> {
  const params = new URLSearchParams();
  params.set('limit', String(query.limit ?? 30));
  params.set('scope', query.scope ?? 'mine');
  if (query.before) params.set('before', query.before);
  if (query.taskState) params.set('task_state', query.taskState);
  if (query.board) params.set('board', query.board);
  if (query.includeClosed) params.set('include_closed', 'true');
  return api.get<Page<AdminTaskItem>>(`/v1/admin/tasks?${params.toString()}`);
}
