import { api } from './client';
import type {
  Page,
  RequirementAssigneesInput,
  RequirementCreateInput,
  RequirementDetail,
  RequirementPriority,
  RequirementStatus,
  RequirementSummary,
  RequirementUpdateInput,
} from './types';

export type AssigneeScope = 'any' | 'me' | 'unassigned';

export interface RequirementQuery {
  limit?: number;
  before?: string | null;
  status?: RequirementStatus[] | null;
  priority?: RequirementPriority[] | null;
  isPublic?: boolean | null;
  /** `me` = 指派给我，`unassigned` = 无人负责，`any` = 不按人筛。 */
  assignee?: AssigneeScope;
  postId?: string | null;
  q?: string | null;
}

function buildQuery(query: RequirementQuery): string {
  const params = new URLSearchParams();
  params.set('limit', String(query.limit ?? 30));
  if (query.before) params.set('before', query.before);
  for (const status of query.status ?? []) params.append('status', status);
  for (const priority of query.priority ?? []) params.append('priority', priority);
  if (query.isPublic !== null && query.isPublic !== undefined) {
    params.set('is_public', String(query.isPublic));
  }
  if (query.assignee && query.assignee !== 'any') params.set('assignee', query.assignee);
  if (query.postId) params.set('post', query.postId);
  if (query.q) params.set('q', query.q.trim());
  return params.toString();
}

export function listRequirements(query: RequirementQuery = {}): Promise<Page<RequirementSummary>> {
  return api.get<Page<RequirementSummary>>(`/v1/admin/requirements?${buildQuery(query)}`);
}

export function getRequirement(id: string): Promise<RequirementDetail> {
  return api.get<RequirementDetail>(`/v1/admin/requirements/${encodeURIComponent(id)}`);
}

export function createRequirement(input: RequirementCreateInput): Promise<RequirementDetail> {
  return api.post<RequirementDetail>('/v1/admin/requirements', input);
}

export function updateRequirement(
  id: string,
  input: RequirementUpdateInput,
): Promise<RequirementDetail> {
  return api.patch<RequirementDetail>(`/v1/admin/requirements/${encodeURIComponent(id)}`, input);
}

export function setRequirementStatus(
  id: string,
  status: RequirementStatus,
): Promise<RequirementDetail> {
  return api.post<RequirementDetail>(`/v1/admin/requirements/${encodeURIComponent(id)}/status`, {
    status,
  });
}

export function setRequirementAssignees(
  id: string,
  input: RequirementAssigneesInput,
): Promise<RequirementDetail> {
  return api.put<RequirementDetail>(
    `/v1/admin/requirements/${encodeURIComponent(id)}/assignees`,
    input,
  );
}

/** 认领只能加自己；退出只能删自己。 */
export function claimRequirement(id: string): Promise<RequirementDetail> {
  return api.post<RequirementDetail>(`/v1/admin/requirements/${encodeURIComponent(id)}/claim`, {});
}

export function unclaimRequirement(id: string): Promise<RequirementDetail> {
  return api.delete<RequirementDetail>(`/v1/admin/requirements/${encodeURIComponent(id)}/claim`);
}

export function setRequirementPosts(id: string, postIds: string[]): Promise<RequirementDetail> {
  return api.put<RequirementDetail>(`/v1/admin/requirements/${encodeURIComponent(id)}/posts`, {
    post_ids: postIds,
  });
}

export function deleteRequirement(id: string): Promise<void> {
  return api.delete<void>(`/v1/admin/requirements/${encodeURIComponent(id)}`);
}
