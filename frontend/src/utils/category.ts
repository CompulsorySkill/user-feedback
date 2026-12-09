/** 分类 / 需求项状态 / 优先级的中文名：UI 里只允许这一份，避免各处各写一遍。 */

import type { PostCategory, RequirementPriority, RequirementStatus } from '@/api/types';

export const CATEGORY_LABELS: Record<string, string> = {
  backlog: '待排期',
  planned: '已计划',
  started: '进行中',
  completed: '已完成',
  not_planned: '不计划',
  duplicate: '重复',
  unclassified: '待处理',
};

/** 时间线 / 徽章用：null（未分类）走 `unclassified` 这一档。 */
export function categoryLabel(category: PostCategory | null): string {
  return CATEGORY_LABELS[category ?? 'unclassified'] ?? '待处理';
}

export const REQUIREMENT_STATUS_LABELS: Record<RequirementStatus, string> = {
  planned: '已计划',
  started: '进行中',
  completed: '已完成',
};

/** 公开路线图对外的措辞：同一个状态，站内叫「已完成」，对外叫「已上线」。 */
export const ROADMAP_STATUS_LABELS: Record<RequirementStatus, string> = {
  planned: '已计划',
  started: '进行中',
  completed: '已上线',
};

export const REQUIREMENT_PRIORITY_LABELS: Record<RequirementPriority, string> = {
  high: '高',
  medium: '中',
  low: '低',
};

export const PRIORITY_ORDER: RequirementPriority[] = ['high', 'medium', 'low'];
