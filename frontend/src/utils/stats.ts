/** 统计页的日期与数值格式化：只在展示层用，口径仍由后端定义。 */

/** `2026-05-01` → `5/1`；窗口长时 X 轴放不下「2026-05-01」这种全量写法。 */
export function formatDayLabel(iso: string): string {
  const [, month, day] = iso.split('-');
  if (!month || !day) return iso;
  return `${Number(month)}/${Number(day)}`;
}

/** `2026-05-01` → `2026年5月1日`，用在 tooltip 与图注里。 */
export function formatDayFull(iso: string): string {
  const [year, month, day] = iso.split('-');
  if (!year || !month || !day) return iso;
  return `${year}年${Number(month)}月${Number(day)}日`;
}

/** 千分位；图表里的数字用同一套格式，避免一处 `1,234` 一处 `1234`。 */
export function formatCount(value: number): string {
  return value.toLocaleString('zh-CN');
}

/** 状态的中文名与配色：图表与图例共用一份，避免两处各写一遍。 */
export const STATUS_LABELS: Record<string, string> = {
  open: '待处理',
  planned: '已规划',
  in_progress: '进行中',
  completed: '已完成',
  closed: '已关闭',
};

export const STATUS_TONES: Record<string, string> = {
  open: 'var(--chart-1)',
  planned: 'var(--chart-2)',
  in_progress: 'var(--chart-3)',
  completed: 'var(--chart-4)',
  closed: 'var(--chart-5)',
};
