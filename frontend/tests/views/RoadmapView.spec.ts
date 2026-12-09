import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { RoadmapItem, RoadmapResponse } from '@/api/types';

const mocks = vi.hoisted(() => ({
  getRoadmap: vi.fn(),
  claimRequirement: vi.fn(),
  unclaimRequirement: vi.fn(),
}));

vi.mock('@/api/roadmap', () => ({ getRoadmap: mocks.getRoadmap }));
vi.mock('@/api/requirements', () => ({
  claimRequirement: mocks.claimRequirement,
  unclaimRequirement: mocks.unclaimRequirement,
}));
vi.mock('vue-router', () => ({
  RouterLink: {
    props: ['to'],
    template: '<a :data-to="to"><slot /></a>',
  },
}));

import RoadmapView from '@/views/RoadmapView.vue';

function item(overrides: Partial<RoadmapItem> = {}): RoadmapItem {
  return {
    id: 'req-1',
    title: '支持导出 CSV',
    status: 'planned',
    priority: 'high',
    assignees: [],
    assigned_to_me: false,
    updated_at: '2026-01-02T00:00:00Z',
    ...overrides,
  };
}

function roadmap(overrides: Partial<RoadmapResponse> = {}): RoadmapResponse {
  return {
    planned: [item()],
    started: [item({ id: 'req-2', title: '评论 Markdown', priority: 'medium' })],
    completed: [item({ id: 'req-3', title: '拼音搜索', priority: 'low' })],
    completed_next_cursor: null,
    ...overrides,
  };
}

describe('RoadmapView', () => {
  beforeEach(() => {
    mocks.getRoadmap.mockReset();
    mocks.claimRequirement.mockReset();
    mocks.unclaimRequirement.mockReset();
    setActivePinia(createPinia());
  });

  it('三个阶段并排三列，卡片样式与空态一致', async () => {
    mocks.getRoadmap.mockResolvedValue(roadmap());
    const wrapper = mount(RoadmapView);
    await flushPromises();

    const columns = wrapper.findAll('[data-column]');
    expect(columns.map((column) => column.attributes('data-column'))).toEqual([
      'planned',
      'started',
      'completed',
    ]);
    expect(columns.map((column) => column.find('h2').text())).toEqual([
      '已计划',
      '进行中',
      '已上线',
    ]);
    // 每列都是 1 张卡片、同样的卡片标记。
    for (const column of columns) {
      expect(column.findAll('[data-roadmap-card]')).toHaveLength(1);
      expect(column.find('[data-roadmap-card]').text()).toContain('优先级');
    }
    expect(wrapper.findAll('[data-roadmap-card]')).toHaveLength(3);
  });

  it('卡片展示指派人，没有指派时就不显示那一段', async () => {
    mocks.getRoadmap.mockResolvedValue(
      roadmap({
        planned: [item({ assignees: ['陈亦', '周予安'] })],
        started: [item({ id: 'req-2', assignees: [] })],
      }),
    );
    const wrapper = mount(RoadmapView);
    await flushPromises();

    const planned = wrapper.find('[data-column="planned"] [data-roadmap-card]');
    expect(planned.find('[data-roadmap-assignees]').text()).toBe('指派 陈亦、周予安');
    expect(planned.text()).toContain('更新于');
    const started = wrapper.find('[data-column="started"] [data-roadmap-card]');
    expect(started.find('[data-roadmap-assignees]').exists()).toBe(false);
  });

  it('不渲染任何计数，空栏只有一句空态', async () => {
    mocks.getRoadmap.mockResolvedValue(roadmap({ started: [], completed: [] }));
    const wrapper = mount(RoadmapView);
    await flushPromises();

    expect(wrapper.text()).not.toMatch(/\d+\s*项/);
    const started = wrapper.find('[data-column="started"]');
    expect(started.findAll('[data-roadmap-card]')).toHaveLength(0);
    expect(started.text()).toContain('这一栏暂时是空的');
  });

  it('已上线栏用游标加载更多，并按 id 去重', async () => {
    mocks.getRoadmap
      .mockResolvedValueOnce(roadmap({ completed_next_cursor: 'cursor-1' }))
      .mockResolvedValueOnce(
        roadmap({
          completed: [item({ id: 'req-3', title: '拼音搜索' }), item({ id: 'req-4' })],
          completed_next_cursor: null,
        }),
      );

    const wrapper = mount(RoadmapView);
    await flushPromises();

    const more = wrapper.findAll('button').find((button) => button.text().includes('加载更多'));
    expect(more).toBeTruthy();
    await more?.trigger('click');
    await flushPromises();

    expect(mocks.getRoadmap).toHaveBeenLastCalledWith('cursor-1');
    const completed = wrapper.find('[data-column="completed"]');
    expect(
      completed.findAll('[data-roadmap-card] a').map((card) => card.attributes('data-to')),
    ).toEqual(['/roadmap/req-3', '/roadmap/req-4']);
    expect(wrapper.findAll('button').some((button) => button.text().includes('加载更多'))).toBe(
      false,
    );
  });

  it('非管理员看不到任何操作按钮', async () => {
    mocks.getRoadmap.mockResolvedValue(roadmap());
    const wrapper = mount(RoadmapView);
    await flushPromises();

    expect(wrapper.find('[data-roadmap-actions]').exists()).toBe(false);
    expect(wrapper.findAll('button').some((button) => button.text() === '新建需求项')).toBe(false);
  });

  it('管理员在卡片上直接认领 / 退出，不必回管理页', async () => {
    mocks.getRoadmap.mockResolvedValue(
      roadmap({ started: [item({ id: 'req-2', assigned_to_me: true })] }),
    );
    mocks.claimRequirement.mockResolvedValue(item());
    mocks.unclaimRequirement.mockResolvedValue(item());

    setActivePinia(createPinia());
    const { useAuthStore } = await import('@/stores/auth');
    useAuthStore().me = {
      authenticated: true,
      is_admin: true,
      is_system_admin: false,
      is_anonymous: false,
      user: {
        id: 1,
        email: 'admin@example.com',
        display_name: '管理员1',
        role: 'admin',
        is_system_admin: false,
      },
    };

    const wrapper = mount(RoadmapView);
    await flushPromises();

    const actions = wrapper.findAll('[data-roadmap-actions]');
    expect(actions).toHaveLength(3);
    // 已认领的项显示「退出」，未认领的显示「认领」。
    const started = wrapper.find('[data-column="started"] [data-roadmap-actions]');
    await started.findAll('button')[0].trigger('click');
    await flushPromises();
    expect(mocks.unclaimRequirement).toHaveBeenCalledWith('req-2');

    const planned = wrapper.find('[data-column="planned"] [data-roadmap-actions]');
    await planned.findAll('button')[0].trigger('click');
    await flushPromises();
    expect(mocks.claimRequirement).toHaveBeenCalledWith('req-1');
  });
});
