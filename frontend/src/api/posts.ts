import { api } from './client';
import type { PostDetail, PostNeighbors, VoteResult } from './types';

export function getPost(id: string): Promise<PostDetail> {
  return api.get<PostDetail>(`/v1/posts/${encodeURIComponent(id)}`);
}

/** 详情页左侧列表：`board` 为空表示跨看板。 */
export function getPostNeighbors(
  id: string,
  boardSlug: string | null = null,
): Promise<PostNeighbors> {
  const query = boardSlug ? `?board=${encodeURIComponent(boardSlug)}` : '';
  return api.get<PostNeighbors>(`/v1/posts/${encodeURIComponent(id)}/neighbors${query}`);
}

export function votePost(id: string): Promise<VoteResult> {
  return api.post<VoteResult>(`/v1/posts/${encodeURIComponent(id)}/vote`);
}

export function unvotePost(id: string): Promise<VoteResult> {
  return api.delete<VoteResult>(`/v1/posts/${encodeURIComponent(id)}/vote`);
}

export function deletePost(id: string): Promise<void> {
  return api.delete<void>(`/v1/posts/${encodeURIComponent(id)}`);
}
