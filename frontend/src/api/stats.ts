import { api } from './client';
import type { StatsSummary, StatsWindow } from './types';

export interface StatsQuery {
  days?: StatsWindow;
  /** 只让状态分布按看板筛选；未知 slug 由后端当作未筛选并在响应里回显 `null`。 */
  board?: string | null;
}

/** 管理端数据统计：一次拉全（指标卡 + 趋势 + 分布 + 任务），窗口只收 7 / 30 / 90。 */
export function getStats({ days = 30, board = null }: StatsQuery = {}): Promise<StatsSummary> {
  const params = new URLSearchParams({ days: String(days) });
  if (board) params.set('board', board);
  return api.get<StatsSummary>(`/v1/admin/stats?${params.toString()}`);
}
