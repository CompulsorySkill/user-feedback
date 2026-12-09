import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '@/api/client';
import type { RoadmapDetail } from '@/api/types';

const mocks = vi.hoisted(() => ({
  getRoadmapItem: vi.fn(),
  claimRequirement: vi.fn(),
  unclaimRequirement: vi.fn(),
  setRequirementStatus: vi.fn(),
  route: { params: {} as Record<string, string> },
}));

vi.mock('@/api/roadmap', () => ({ getRoadmapItem: mocks.getRoadmapItem }));
vi.mock('@/api/requirements', () => ({
  claimRequirement: mocks.claimRequirement,
  unclaimRequirement: mocks.unclaimRequirement,
  setRequirementStatus: mocks.setRequirementStatus,
}));
vi.mock('vue-router', async () => {
  const { reactive } = await import('vue');
  const route = reactive({ params: {} as Record<string, string> });
  mocks.route = route;
  return {
    useRoute: () => route,
    RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
  };
});

import RoadmapDetailView from '@/views/RoadmapDetailView.vue';

function detail(overrides: Partial<RoadmapDetail> = {}): RoadmapDetail {
  return {
    id: 'req-1',
    title: '支持导出 CSV',
    status: 'started',
    priority: 'high',
    assignees: ['陈亦'],
    assigned_to_me: false,
    updated_at: '2026-01-02T00:00:00Z',
    content: {
      type: 'doc',
      content: [{ type: 'paragraph', content: [{ type: 'text', text: '正文说明' }] }],
    },
    related_posts: [
      {
        post_id: 'post-1',
        title: '希望支持导出',
        board_slug: 'product',
        board_name: '功能需求',
        category: 'started',
        status: 'open',
      },
    ],
    related_next_cursor: null,
    ...overrides,
  };
}

describe('RoadmapDetailView', () => {
  beforeEach(() => {
    mocks.getRoadmapItem.mockReset();
    mocks.claimRequirement.mockReset();
    mocks.unclaimRequirement.mockReset();
    mocks.setRequirementStatus.mockReset();
    mocks.route.params = { id: 'req-1' };
    setActivePinia(createPinia());
  });

  it('按反馈详情页的版式渲染：标题、状态、指派、正文与相关反馈', async () => {
    mocks.getRoadmapItem.mockResolvedValue(detail());
    const wrapper = mount(RoadmapDetailView);
    await flushPromises();

    expect(wrapper.find('.post-detail-layout').exists()).toBe(true);
    expect(wrapper.find('.post-detail h1').text()).toBe('支持导出 CSV');
    expect(wrapper.find('[data-requirement-status]').text()).toContain('进行中');
    expect(wrapper.find('[data-detail-assignees]').text()).toBe('指派 陈亦');
    expect(wrapper.find('.rich-text').text()).toContain('正文说明');
    expect(wrapper.find('[data-related-posts]').text()).toContain('希望支持导出');
    expect(wrapper.find('[data-related-posts]').text()).toContain('功能需求');
    // 进度条把「进行中」之前的阶段点亮。
    const stages = wrapper.findAll('[data-stage-track] li');
    expect(stages.map((stage) => stage.text())).toEqual(['已计划', '进行中', '已上线']);
    expect(stages[0].classes().join(' ')).toContain('text-foreground');
    expect(stages[2].classes().join(' ')).toContain('text-muted-foreground');
  });

  it('没有正文与相关反馈时各自给空态', async () => {
    mocks.getRoadmapItem.mockResolvedValue(
      detail({ content: null, assignees: [], related_posts: [] }),
    );
    const wrapper = mount(RoadmapDetailView);
    await flushPromises();

    expect(wrapper.text()).toContain('这个需求项还没有正文。');
    expect(wrapper.find('[data-empty-related]').exists()).toBe(true);
    expect(wrapper.find('[data-detail-assignees]').exists()).toBe(false);
  });

  it('未公开 / 不存在的需求项落空态，不显示正文骨架', async () => {
    mocks.getRoadmapItem.mockRejectedValue(
      new ApiError(404, 'REQUIREMENT_NOT_FOUND', '需求项不存在'),
    );
    const wrapper = mount(RoadmapDetailView);
    await flushPromises();

    expect(wrapper.find('[data-roadmap-missing]').exists()).toBe(true);
    expect(wrapper.find('.post-detail').exists()).toBe(false);
  });

  it('非管理员看不到操作区', async () => {
    mocks.getRoadmapItem.mockResolvedValue(detail());
    const wrapper = mount(RoadmapDetailView);
    await flushPromises();

    expect(wrapper.find('[data-admin-actions]').exists()).toBe(false);
  });

  it('管理员在公开页直接认领与推进状态', async () => {
    mocks.getRoadmapItem.mockResolvedValue(detail());
    mocks.claimRequirement.mockResolvedValue({});
    mocks.setRequirementStatus.mockResolvedValue({});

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

    const wrapper = mount(RoadmapDetailView);
    await flushPromises();

    const actions = wrapper.find('[data-admin-actions]');
    expect(actions.exists()).toBe(true);

    await actions.findAll('button')[0].trigger('click');
    await flushPromises();
    expect(mocks.claimRequirement).toHaveBeenCalledWith('req-1');

    // 「进行中」的下一步是标记完成；已完成的项没有可推进的按钮。
    const refreshed = wrapper.find('[data-admin-actions]');
    expect(refreshed.text()).toContain('标记完成');
    await refreshed.findAll('button')[1].trigger('click');
    await flushPromises();
    expect(mocks.setRequirementStatus).toHaveBeenCalledWith('req-1', 'completed');
  });

  it('已认领的项给出「退出认领」', async () => {
    mocks.getRoadmapItem.mockResolvedValue(detail({ assigned_to_me: true, status: 'planned' }));
    mocks.unclaimRequirement.mockResolvedValue({});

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

    const wrapper = mount(RoadmapDetailView);
    await flushPromises();

    const actions = wrapper.find('[data-admin-actions]');
    expect(actions.text()).toContain('退出认领');
    expect(actions.text()).toContain('进入进行中');
    await actions.findAll('button')[0].trigger('click');
    await flushPromises();
    expect(mocks.unclaimRequirement).toHaveBeenCalledWith('req-1');
  });
});
