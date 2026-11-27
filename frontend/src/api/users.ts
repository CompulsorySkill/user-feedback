import { api } from './client';
import type { AdminUserItem, Page } from './types';

export type EffectiveRole = 'user' | 'admin' | 'system_admin';

export interface AdminUserQuery {
  limit?: number;
  before_id?: number | null;
  q?: string | null;
  role?: EffectiveRole | null;
}

/** 用户目录（管理员）：id 倒序 keyset 分页，与审计日志同一套游标语义。 */
export function listAdminUsers(query: AdminUserQuery = {}): Promise<Page<AdminUserItem>> {
  const params = new URLSearchParams();
  params.set('limit', String(query.limit ?? 30));
  if (query.before_id) params.set('before_id', String(query.before_id));
  if (query.q) params.set('q', query.q);
  if (query.role) params.set('role', query.role);
  return api.get<Page<AdminUserItem>>(`/v1/admin/users?${params.toString()}`);
}

/** 系统管理员提升 / 降级管理员；system_admin 只能由 ADMIN_EMAILS 指定。 */
export function updateAdminUserRole(
  userId: number,
  role: 'user' | 'admin',
): Promise<AdminUserItem> {
  return api.patch<AdminUserItem>(`/v1/admin/users/${userId}/role`, { role });
}
