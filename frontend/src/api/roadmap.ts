import { api } from './client';
import type { RoadmapDetail, RoadmapResponse } from './types';

/** 公开路线图：三个栏目一次拿全；已完成列表用游标翻页。 */
export function getRoadmap(completedCursor: string | null = null): Promise<RoadmapResponse> {
  const params = new URLSearchParams();
  if (completedCursor) params.set('completed_cursor', completedCursor);
  const suffix = params.toString();
  return api.get<RoadmapResponse>(`/v1/roadmap${suffix ? `?${suffix}` : ''}`);
}

export function getRoadmapItem(
  id: string,
  relatedCursor: string | null = null,
): Promise<RoadmapDetail> {
  const params = new URLSearchParams();
  if (relatedCursor) params.set('related_cursor', relatedCursor);
  const suffix = params.toString();
  return api.get<RoadmapDetail>(
    `/v1/roadmap/${encodeURIComponent(id)}${suffix ? `?${suffix}` : ''}`,
  );
}
