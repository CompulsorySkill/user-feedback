import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h } from 'vue';

import type { StatsSummary, StatsWindow } from '@/api/types';

const mocks = vi.hoisted(() => ({
  getStats: vi.fn(),
  replace: vi.fn(async () => {}),
  route: { query: {} } as { query: Record<string, string> },
}));

vi.mock('@/api/stats', () => ({ getStats: mocks.getStats }));

// 真路由会把懒加载组件拖进来，这里只要 `query.days` 与 `replace` 的行为。
vi.mock('vue-router', async () => {
  const { reactive } = await import('vue');
  const route = reactive<{ query: Record<string, string> }>({ query: {} });
  mocks.route = route;
  return { useRoute: () => route, useRouter: () => ({ replace: mocks.replace }) };
});

// 图表依赖 canvas / 浏览器布局，组件测试只验证「给没给数据、要不要空态」。
vi.mock('@/components/ActiveUserChart.vue', () => ({
  default: defineComponent({
    props: ['points'],
    setup: (props) => () => h('div', { 'data-active-chart': '' }, `${props.points.length} 天`),
  }),
}));

vi.mock('@/components/RequirementTrendChart.vue', () => ({
  default: defineComponent({
    props: ['points'],
    setup: (props) => () => h('div', { 'data-requirement-trend': '' }, `${props.points.length} 天`),
  }),
}));

vi.mock('@/components/PostTrendChart.vue', () => ({
  default: defineComponent({
    props: ['points'],
    setup: (props) => () => h('div', { 'data-trend-chart': '' }, `${props.points.length} 点`),
  }),
}));

import { Select } from '@/components/ui/select';
import AdminStatsView from '@/views/AdminStatsView.vue';

// 身份变化走 window 事件，组件不卸载就会一直挂着监听器。
enableAutoUnmount(afterEach);

function series(days: number, counts: number[] = []): StatsSummary['series'] {
  const end = Date.UTC(2026, 4, 1);
  return Array.from({ length: days }, (_, index) => {
    const date = new Date(end - (days - 1 - index) * 86_400_000);
    return {
      date: date.toISOString().slice(0, 10),
      count: counts[index] ?? 0,
    };
  });
}

function activeSeries(
  days: number,
  perDay: Array<Record<string, number>> = [],
): StatsSummary['active_user_series'] {
  const end = Date.UTC(2026, 4, 1);
  return Array.from({ length: days }, (_, index) => {
    const date = new Date(end - (days - 1 - index) * 86_400_000);
    return { date: date.toISOString().slice(0, 10), counts: perDay[index] ?? {} };
  });
}

function summary(overrides: Partial<StatsSummary> = {}): StatsSummary {
  return {
    days: 30,
    board: null,
    counts: {
      posts: 128,
      unclosed: 73,
      closed: 55,
      recent: 11,
      active_users: 6,
      active_anonymous: 3,
      requirements_open: 2,
      requirements_done: 3,
    },
    series: series(30, [1, 0, 2]),
    active_user_series: activeSeries(30, [
      { u1: 1, anonymous: 1 },
      { u1: 1, u2: 1, anonymous: 1, other: 1 },
      { u2: 1, anonymous: 1 },
    ]),
    requirement_series: series(30).map((point) => ({ ...point, created: 0, completed: 0 })),
    requirement_assignees: [],
    top_users: [
      { user_id: 1, name: 'Alice', actions: 9 },
      { user_id: 2, name: 'bob@example.com', actions: 4 },
    ],
    requirements: {
      total: 5,
      open: 2,
      done: 3,
      unassigned: 1,
      completion_rate: 0.6,
      avg_days: 1.5,
    },
    category_breakdown: [
      { category: null, count: 40 },
      { category: 'backlog', count: 10 },
      { category: 'planned', count: 8 },
      { category: 'started', count: 15 },
      { category: 'completed', count: 40 },
      { category: 'not_planned', count: 15 },
      { category: 'duplicate', count: 0 },
    ],
    board_breakdown: [
      { slug: 'product', name: '功能建议', count: 100 },
      { slug: 'bugs', name: '问题反馈', count: 20 },
    ],
    ...overrides,
  };
}

function emptyBreaks(): Partial<StatsSummary> {
  return {
    category_breakdown: [
      { category: null, count: 0 },
      { category: 'backlog', count: 0 },
      { category: 'planned', count: 0 },
      { category: 'started', count: 0 },
      { category: 'completed', count: 0 },
      { category: 'not_planned', count: 0 },
      { category: 'duplicate', count: 0 },
    ],
    board_breakdown: [{ slug: 'product', name: '功能建议', count: 0 }],
  };
}

async function mountView() {
  const wrapper = mount(AdminStatsView);
  await flushPromises();
  return wrapper;
}

describe('AdminStatsView 骨架', () => {
  beforeEach(() => {
    mocks.getStats.mockReset();
    mocks.replace.mockClear();
    mocks.route.query = {};
    mocks.getStats.mockResolvedValue(summary());
  });

  it('默认按 30 天窗口拉取一次，并把窗口写进 URL', async () => {
    await mountView();

    expect(mocks.getStats).toHaveBeenCalledTimes(1);
    const query = mocks.getStats.mock.calls[0][0] as { days: StatsWindow; board: null };
    expect(query.days).toBe(30);
    expect(query.board).toBeNull();
    expect(mocks.replace).toHaveBeenCalledWith({ query: { days: '30' } });
  });

  it('展示四格指标：反馈总数 / 未关闭 / 近 7 天新增 / 已关闭', async () => {
    const wrapper = await mountView();

    const labels = wrapper.findAll('[data-stat-label]').map((label) => label.text());
    expect(labels).toEqual(['反馈总数', '未关闭', '近 7 天新增', '已关闭']);
    const values = wrapper.findAll('[data-stat-value]').map((value) => value.text());
    expect(values).toEqual(['128', '73', '11', '55']);
  });

  it('有数据时渲染趋势图并标出窗口合计', async () => {
    const wrapper = await mountView();

    expect(wrapper.find('[data-trend-chart]').text()).toBe('30 点');
    expect(wrapper.text()).toContain('近 30 天新增反馈');
    expect(wrapper.text()).toContain('共 3 条');
    expect(wrapper.find('[data-empty-trend]').exists()).toBe(false);
  });

  it('窗口内没有新增时走 Empty，不渲染空坐标系', async () => {
    mocks.getStats.mockResolvedValue(summary({ series: series(30) }));
    const wrapper = await mountView();

    expect(wrapper.find('[data-trend-chart]').exists()).toBe(false);
    expect(wrapper.find('[data-empty-trend]').exists()).toBe(true);
    expect(wrapper.text()).toContain('这段时间还没有新增反馈');
  });

  it('加载中只显示加载态，不闪空态', async () => {
    mocks.getStats.mockReturnValue(new Promise(() => {}));
    const wrapper = mount(AdminStatsView);
    await flushPromises();

    expect(wrapper.text()).toContain('正在加载统计数据');
    expect(wrapper.find('[data-stat]').exists()).toBe(false);
    expect(wrapper.find('[data-empty-trend]').exists()).toBe(false);
  });

  it('请求失败显示一次错误与重试按钮，重试成功后渲染数据', async () => {
    mocks.getStats.mockRejectedValueOnce(new Error('boom'));
    const wrapper = await mountView();

    expect(wrapper.text()).toContain('无法加载统计数据');
    const retry = wrapper.findAll('button').find((button) => button.text().includes('重试'));
    expect(retry).toBeTruthy();

    await retry!.trigger('click');
    await flushPromises();
    expect(mocks.getStats).toHaveBeenCalledTimes(2);
    expect(wrapper.findAll('[data-stat]')).toHaveLength(4);
  });

  it('身份变化后重拉，退出登录不会残留上一次的统计', async () => {
    await mountView();
    expect(mocks.getStats).toHaveBeenCalledTimes(1);

    window.dispatchEvent(new Event('feedback:auth-changed'));
    await flushPromises();

    expect(mocks.getStats).toHaveBeenCalledTimes(2);
  });
});

describe('AdminStatsView 窗口', () => {
  beforeEach(() => {
    mocks.getStats.mockReset();
    mocks.replace.mockClear();
    mocks.route.query = {};
    mocks.getStats.mockResolvedValue(summary());
  });

  it('URL 里的 days 生效', async () => {
    mocks.route.query = { days: '7' };

    await mountView();

    expect(mocks.getStats).toHaveBeenCalledWith({ days: 7, board: null });
    // 已经是合法值，不需要改写 URL。
    expect(mocks.replace).not.toHaveBeenCalled();
  });

  it('非法 days 回落 30', async () => {
    mocks.route.query = { days: '999' };

    await mountView();

    expect(mocks.getStats).toHaveBeenCalledWith({ days: 30, board: null });
    expect(mocks.replace).toHaveBeenCalledWith({ query: { days: '30' } });
  });

  it('选窗口写回路由，不直接改本地状态', async () => {
    const wrapper = await mountView();
    mocks.replace.mockClear();

    wrapper.findComponent(Select).vm.$emit('update:modelValue', '90');
    await flushPromises();

    expect(mocks.replace).toHaveBeenCalledWith({ query: { days: '90' } });
  });

  it('切窗口失败时保留上一屏数据，只提示不整页清空', async () => {
    const wrapper = await mountView();
    expect(wrapper.findAll('[data-stat]')).toHaveLength(4);

    mocks.getStats.mockRejectedValueOnce(new Error('boom'));
    mocks.route.query = { days: '7' };
    await flushPromises();

    expect(mocks.getStats).toHaveBeenLastCalledWith({ days: 7, board: null });
    expect(wrapper.find('[data-refresh-error]').exists()).toBe(true);
    expect(wrapper.findAll('[data-stat]')).toHaveLength(4);
    expect(wrapper.text()).toContain('无法加载统计数据');
  });
});

describe('AdminStatsView 分布', () => {
  beforeEach(() => {
    mocks.getStats.mockReset();
    mocks.replace.mockClear();
    mocks.route.query = {};
    mocks.getStats.mockResolvedValue(summary());
  });

  it('分类图例固定七档并带占比', async () => {
    const wrapper = await mountView();

    const rows = wrapper.findAll('[data-category-row]');
    expect(rows).toHaveLength(7);
    expect(rows.map((row) => row.text())).toEqual([
      expect.stringContaining('待处理'),
      expect.stringContaining('待排期'),
      expect.stringContaining('已计划'),
      expect.stringContaining('进行中'),
      expect.stringContaining('已完成'),
      expect.stringContaining('不计划'),
      expect.stringContaining('重复'),
    ]);
    // 40 / 128 ≈ 31%
    expect(rows[0].text()).toContain('31%');
  });

  it('看板分布只画有反馈的看板', async () => {
    mocks.getStats.mockResolvedValue(
      summary({
        board_breakdown: [
          { slug: 'busy', name: '热闹的看板', count: 20 },
          { slug: 'quiet', name: '没人的看板', count: 0 },
        ],
      }),
    );
    const wrapper = await mountView();

    const rows = wrapper.findAll('[data-board-row]');
    expect(rows).toHaveLength(1);
    expect(rows[0].text()).toContain('热闹的看板');
  });

  it('分布数据全为 0 时两张图各自走 Empty', async () => {
    mocks.getStats.mockResolvedValue(summary(emptyBreaks()));
    const wrapper = await mountView();

    expect(wrapper.find('[data-empty-category]').exists()).toBe(true);
    expect(wrapper.find('[data-empty-board]').exists()).toBe(true);
    expect(wrapper.find('[data-category-row]').exists()).toBe(false);
    expect(wrapper.find('[data-board-row]').exists()).toBe(false);
  });
});

describe('AdminStatsView 活跃用户与需求项', () => {
  beforeEach(() => {
    mocks.getStats.mockReset();
    mocks.replace.mockClear();
    mocks.route.query = {};
    mocks.getStats.mockResolvedValue(summary());
  });

  it('活跃用户卡片：图在左、图例兼榜单在右，登录与匿名分开计数', async () => {
    const wrapper = await mountView();

    expect(wrapper.get('[data-active-summary]').text()).toContain('登录 6 人 · 匿名 3');
    expect(wrapper.find('[data-active-chart]').text()).toBe('30 天');

    const legend = wrapper.findAll('[data-legend-item]');
    // Top 5 里实际有数据的两人 + 匿名 + 其他（other 只有一天有值）。
    expect(legend).toHaveLength(4);
    expect(legend[0].text()).toContain('Alice');
    expect(legend[0].text()).toContain('2'); // 在场两天
    expect(legend[1].text()).toContain('bob@example.com');
    expect(legend[2].text()).toContain('匿名');
    expect(legend[2].text()).toContain('3');
    expect(legend[3].text()).toContain('其他');
    expect(legend[3].text()).toContain('1');
    expect(wrapper.find('[data-empty-active]').exists()).toBe(false);
  });

  it('窗口内没有登录用户参与时整块走 Empty', async () => {
    mocks.getStats.mockResolvedValue(
      summary({
        counts: {
          posts: 0,
          unclosed: 0,
          closed: 0,
          recent: 0,
          active_users: 0,
          active_anonymous: 0,
          requirements_open: 0,
          requirements_done: 0,
        },
        active_user_series: activeSeries(30),
        top_users: [],
      }),
    );
    const wrapper = await mountView();

    expect(wrapper.find('[data-active-chart]').exists()).toBe(false);
    expect(wrapper.find('[data-legend-item]').exists()).toBe(false);
    expect(wrapper.find('[data-empty-active]').exists()).toBe(true);
  });

  it('需求项概览显示五项数字与完成率进度条', async () => {
    const wrapper = await mountView();

    const overview = wrapper.get('[data-requirement-overview]');
    expect(overview.text()).toContain('需求项总数');
    expect(overview.text()).toContain('无人负责');
    expect(overview.text()).toContain('完成率 60%');
    expect(overview.text()).toContain('1.5 天');
    expect(overview.get('[data-requirement-progress]').attributes('aria-valuenow')).toBe('60');
  });

  it('没有已完成需求项时不编造平均时长', async () => {
    mocks.getStats.mockResolvedValue(
      summary({
        requirements: {
          total: 1,
          open: 1,
          done: 0,
          unassigned: 0,
          completion_rate: 0,
          avg_days: null,
        },
      }),
    );
    const wrapper = await mountView();

    const overview = wrapper.get('[data-requirement-overview]');
    expect(overview.text()).toContain('—');
    expect(overview.text()).not.toContain('NaN');
    expect(overview.get('[data-requirement-progress]').attributes('aria-valuenow')).toBe('0');
  });

  it('一个任务都没有时隐藏进度条并说明', async () => {
    mocks.getStats.mockResolvedValue(
      summary({
        requirements: {
          total: 0,
          open: 0,
          done: 0,
          unassigned: 2,
          completion_rate: 0,
          avg_days: null,
        },
      }),
    );
    const wrapper = await mountView();

    const overview = wrapper.get('[data-requirement-overview]');
    expect(overview.text()).toContain('还没有需求项');
    expect(overview.find('[data-requirement-progress]').exists()).toBe(false);
    // 待认领仍然要显示：没有任务不等于没有 @。
    expect(overview.text()).toContain('无人负责');
  });
});

describe('AdminStatsView 状态分布的看板筛选', () => {
  beforeEach(() => {
    mocks.getStats.mockReset();
    mocks.replace.mockClear();
    mocks.route.query = {};
    mocks.getStats.mockResolvedValue(summary());
  });

  it('页头有看板筛选，默认为「全部看板」', async () => {
    const wrapper = await mountView();

    // 时间窗 + 看板，两个都在页头。
    const picker = wrapper.get('[data-board-picker]');
    expect(picker.findAllComponents(Select)).toHaveLength(1);
    expect(picker.findComponent(Select).props('modelValue')).toBe('all');
    expect(wrapper.find('[data-board-filter-hint]').exists()).toBe(false);
  });

  it('选中看板写回 URL，并把 board 传给接口', async () => {
    const wrapper = await mountView();
    // onMounted 已经把 days 写回 URL；这里让 mock 路由跟上，模拟真实 router.replace 的效果。
    mocks.route.query = { days: '30' };
    mocks.replace.mockClear();

    wrapper.findAllComponents(Select).at(-1)!.vm.$emit('update:modelValue', 'bugs');
    await flushPromises();

    expect(mocks.replace).toHaveBeenCalledWith({ query: { days: '30', board: 'bugs' } });

    mocks.route.query = { days: '30', board: 'bugs' };
    mocks.getStats.mockResolvedValue(
      summary({
        board: { slug: 'bugs', name: '问题反馈' },
        category_breakdown: [
          { category: null, count: 5 },
          { category: 'backlog', count: 0 },
          { category: 'planned', count: 0 },
          { category: 'started', count: 0 },
          { category: 'completed', count: 0 },
          { category: 'not_planned', count: 0 },
          { category: 'duplicate', count: 0 },
        ],
      }),
    );
    await flushPromises();

    expect(mocks.getStats).toHaveBeenLastCalledWith({ days: 30, board: 'bugs' });
    expect(wrapper.find('[data-board-filter-hint]').text()).toContain('问题反馈');
    expect(wrapper.findAll('[data-category-row]')).toHaveLength(7);

    // 看板视角：五个全站标记（活跃用户 / 看板分布 / 需求项概览 / 需求项流转 / 负责人）。
    expect(wrapper.findAll('[data-site-scope]')).toHaveLength(5);
  });

  it('URL 上有已删除的看板时，按后端回显把该键摘掉', async () => {
    mocks.route.query = { days: '30', board: 'deleted' };
    // 后端对未知 slug 返回 board: null。
    mocks.getStats.mockResolvedValue(summary({ board: null }));

    const wrapper = await mountView();

    expect(mocks.getStats).toHaveBeenCalledWith({ days: 30, board: 'deleted' });
    expect(mocks.replace).toHaveBeenCalledWith({ query: { days: '30' } });
    expect(wrapper.find('[data-board-filter-hint]').exists()).toBe(false);
  });

  it('选「全部看板」时从 URL 上移除 board', async () => {
    mocks.route.query = { days: '30', board: 'bugs' };
    mocks.getStats.mockResolvedValue(summary({ board: { slug: 'bugs', name: '问题反馈' } }));
    const wrapper = await mountView();
    mocks.replace.mockClear();

    wrapper.findAllComponents(Select).at(-1)!.vm.$emit('update:modelValue', 'all');
    await flushPromises();

    expect(mocks.replace).toHaveBeenCalledWith({ query: { days: '30' } });
  });
});

describe('AdminStatsView 任务图表', () => {
  beforeEach(() => {
    mocks.getStats.mockReset();
    mocks.replace.mockClear();
    mocks.route.query = {};
    mocks.getStats.mockResolvedValue(summary());
  });

  it('有流转时渲染趋势图并给出窗口合计', async () => {
    mocks.getStats.mockResolvedValue(
      summary({
        requirement_series: series(30).map((point, index) => ({
          ...point,
          created: index === 28 ? 2 : 0,
          completed: index === 29 ? 1 : 0,
        })),
      }),
    );
    const wrapper = await mountView();

    expect(wrapper.find('[data-requirement-trend]').exists()).toBe(true);
    // 图例把颜色和数字绑在一起，不再只靠一句话。
    const legend = wrapper.get('[data-requirement-flow-legend]');
    expect(legend.text()).toContain('新建');
    expect(legend.text()).toContain('2');
    expect(legend.text()).toContain('完成');
    expect(legend.text()).toContain('1');
    expect(wrapper.find('[data-empty-requirement-flow]').exists()).toBe(false);
  });

  it('没有流转时趋势图走 Empty', async () => {
    const wrapper = await mountView();

    expect(wrapper.find('[data-requirement-trend]').exists()).toBe(false);
    expect(wrapper.find('[data-empty-requirement-flow]').exists()).toBe(true);
  });

  it('负责人榜单按接口顺序渲染，未完成与已完成分段', async () => {
    mocks.getStats.mockResolvedValue(
      summary({
        requirement_assignees: [
          { name: '林小满', open: 1, done: 3 },
          { name: '陈亦', open: 2, done: 0 },
        ],
      }),
    );
    const wrapper = await mountView();

    const rows = wrapper.findAll('[data-assignee-row]');
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain('林小满');
    expect(rows[0].text()).toContain('4');
    expect(wrapper.get('[data-assignee-legend]').text()).toContain('已完成');
    // 4 个任务里完成 3 个 → 完成段 75%。
    expect(rows[0].get('[data-done-bar]').attributes('style')).toContain('width: 75%');
    expect(rows[1].get('[data-done-bar]').attributes('style')).toContain('width: 0%');
    expect(wrapper.find('[data-empty-assignees]').exists()).toBe(false);
  });

  it('没有人接受任务时负责人区走 Empty', async () => {
    const wrapper = await mountView();

    expect(wrapper.find('[data-assignee-row]').exists()).toBe(false);
    expect(wrapper.find('[data-empty-assignees]').exists()).toBe(true);
  });
});
