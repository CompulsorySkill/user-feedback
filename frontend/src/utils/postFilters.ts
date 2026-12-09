import type { PostCategory } from '@/api/types';

export type PostSort = 'recent' | 'top';

/** 列表筛选的取值：6 个分类 + 「未分类」哨兵（SQL 侧翻成 `IS NULL`）。 */
export type PostCategoryFilter = PostCategory | 'unclassified';

export const POST_CATEGORIES: PostCategory[] = [
  'backlog',
  'planned',
  'started',
  'completed',
  'not_planned',
  'duplicate',
];

export const POST_CATEGORY_FILTERS: PostCategoryFilter[] = [...POST_CATEGORIES, 'unclassified'];

const VALID_CATEGORIES = new Set<string>(POST_CATEGORY_FILTERS);
export const MAX_FILTER_TAGS = 5;

/** URL 中 category 可能是单个值（?category=planned）或数组（?category=planned&category=duplicate）。 */
export function normalizeCategories(value: unknown): PostCategoryFilter[] {
  const raw = Array.isArray(value) ? value : value === undefined || value === null ? [] : [value];
  const categories: PostCategoryFilter[] = [];
  for (const item of raw) {
    if (typeof item !== 'string' || !VALID_CATEGORIES.has(item)) continue;
    const category = item as PostCategoryFilter;
    if (!categories.includes(category)) categories.push(category);
  }
  return categories;
}

export function normalizeSearch(value: unknown): string {
  return typeof value === 'string' ? value.trim().slice(0, 100) : '';
}

/** URL 中 tag 可能是单个字符串（?tag=a）或数组（?tag=a&tag=b）。 */
export function normalizeTags(value: unknown): string[] {
  const raw = Array.isArray(value) ? value : value === undefined || value === null ? [] : [value];
  const seen = new Set<string>();
  const tags: string[] = [];
  for (const item of raw) {
    if (typeof item !== 'string') continue;
    const name = item.trim().slice(0, 24);
    const key = name.toLocaleLowerCase();
    if (!name || seen.has(key)) continue;
    seen.add(key);
    tags.push(name);
    if (tags.length >= MAX_FILTER_TAGS) break;
  }
  return tags;
}

/** 作者筛选：显示名或匿名昵称，最长 120（与后端一致）。 */
export function normalizeAuthor(value: unknown): string | null {
  const name = typeof value === 'string' ? value.trim().slice(0, 120) : '';
  return name || null;
}

export function normalizeSort(value: unknown): PostSort {
  return value === 'top' ? 'top' : 'recent';
}

export interface PostQueryOptions {
  limit?: number;
  cursor?: string | null;
  categories?: PostCategoryFilter[] | null;
  author?: string | null;
  sort?: PostSort;
  q?: string | null;
  tags?: string[];
  board?: string | null;
}

export function buildPostQuery(options: PostQueryOptions): string {
  const params = new URLSearchParams();
  params.set('limit', String(options.limit ?? 10));
  if (options.cursor) params.set('cursor', options.cursor);
  for (const category of normalizeCategories(options.categories)) {
    params.append('category', category);
  }
  if (options.author) params.set('author', options.author);
  params.set('sort', options.sort ?? 'recent');
  if (options.q) params.set('q', options.q.trim());
  for (const tag of normalizeTags(options.tags)) params.append('tag', tag);
  if (options.board) params.set('board', options.board);
  return params.toString();
}
