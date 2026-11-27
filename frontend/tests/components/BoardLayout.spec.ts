import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';

import type { Board } from '@/api/types';
import BoardLayout from '@/components/BoardLayout.vue';

function board(overrides: Partial<Board> = {}): Board {
  return {
    id: 1,
    slug: 'product',
    name: '功能需求',
    description: null,
    permissions: { post: 'anonymous', vote: 'anonymous', comment: 'anonymous' },
    can_post: true,
    can_vote: true,
    can_comment: true,
    post_count: 3,
    created_at: '2026-03-01T12:00:00Z',
    ...overrides,
  };
}

function mountLayout(props: Record<string, unknown> = {}) {
  return mount(BoardLayout, {
    props: {
      state: 'ready',
      boards: [board()],
      totalCount: 3,
      ...props,
    },
    slots: {
      header: '<div class="header-stub">页头</div>',
      default: '<div class="feed-stub">信息流</div>',
    },
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
      },
    },
  });
}

describe('BoardLayout 看板外壳', () => {
  it('加载态只显示加载行，不渲染侧栏', () => {
    const wrapper = mountLayout({ state: 'loading', loadingText: '正在加载看板…' });

    expect(wrapper.get('.loading-line').text()).toContain('正在加载看板…');
    expect(wrapper.find('.board-layout').exists()).toBe(false);
    expect(wrapper.find('.board-sidebar').exists()).toBe(false);
  });

  it('错误态显示服务端文案并可重试', async () => {
    const wrapper = mountLayout({ state: 'error', errorMessage: '看板不存在或未公开。' });

    expect(wrapper.get('.inline-error').text()).toContain('看板不存在或未公开。');
    expect(wrapper.find('.board-layout').exists()).toBe(false);

    await wrapper.get('.inline-error button').trigger('click');
    expect(wrapper.emitted('retry')).toHaveLength(1);
  });

  it('就绪态渲染侧栏、页头插槽与信息流插槽', () => {
    const wrapper = mountLayout();

    expect(wrapper.get('.header-stub').text()).toBe('页头');
    expect(wrapper.get('.feed-stub').text()).toBe('信息流');

    const navItems = wrapper.findAll('.board-nav-item');
    expect(navItems.map((item) => item.text())).toEqual(['全部反馈3', '功能需求3']);
    expect(navItems[0]?.attributes('data-to')).toBe('/b');
    expect(navItems[1]?.attributes('data-to')).toBe('/b/product');
    // 没有指定当前看板时，「全部反馈」自己就是当前页
    expect(navItems[0]?.classes()).toContain('is-active');
  });

  it('没有看板时退化成单列布局', () => {
    const wrapper = mountLayout({ boards: [], totalCount: 0 });

    expect(wrapper.get('.board-layout').classes()).toContain('board-layout-single');
    expect(wrapper.find('.board-sidebar').exists()).toBe(false);
  });

  it('高亮当前看板，「全部反馈」不再高亮', () => {
    const wrapper = mountLayout({ activeSlug: 'product' });

    const active = wrapper.findAll('.board-nav-item.is-active');
    expect(active.map((item) => item.text())).toEqual(['功能需求3']);
  });
});
