import { api } from './client';
import type { PostCategory, PostDetail } from './types';

export interface PostUpdateInput {
  title?: string;
  content?: import('@/types/content').JSONContent;
  tags?: string[];
  board_slug?: string;
  /** 空串清空已填的联系方式；不传表示不改。 */
  contact?: string;
}

/** 管理员设置处置分类；`null` = 未分类。`status` 由服务端派生，不接受写入。 */
export function updatePostCategory(id: string, category: PostCategory | null): Promise<PostDetail> {
  return api.patch<PostDetail>(`/v1/posts/${encodeURIComponent(id)}/category`, { category });
}

/** 作者的「不再需要了」：单向关闭，作者自己不能重开。 */
export function closePost(id: string): Promise<PostDetail> {
  return api.post<PostDetail>(`/v1/posts/${encodeURIComponent(id)}/close`, {});
}

/** 管理员撤销作者的关闭；分类是终态时 status 仍为 closed。 */
export function reopenPost(id: string): Promise<PostDetail> {
  return api.post<PostDetail>(`/v1/posts/${encodeURIComponent(id)}/reopen`, {});
}

export function updatePost(id: string, input: PostUpdateInput): Promise<PostDetail> {
  return api.patch<PostDetail>(`/v1/posts/${encodeURIComponent(id)}`, input);
}
