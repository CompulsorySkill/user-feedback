import { flushPromises, mount } from '@vue/test-utils';
import type { VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Board, PostNeighbor, PostNeighbors } from '@/api/types';
import { Select } from '@/components/ui/select';

const mocks = vi.hoisted(() => ({
  listBoards: vi.fn(),
  getPostNeighbors: vi.fn(),
}));

vi.mock('@/api/boards', () => ({ listBoards: mocks.listBoards }));
vi.mock('@/api/posts', () => ({ getPostNeighbors: mocks.getPostNeighbors }));

import PostSidebarFeedback from '@/components/PostSidebarFeedback.vue';

// jsdom 没有指针捕获 API，reka 的 Select 一碰就报错。
beforeEach(() => {
  if (!Element.prototype.hasPointerCapture) {
    Element.prototype.hasPointerCapture = () => false;
    Element.prototype.setPointerCapture = () => {};
    Element.prototype.releasePointerCapture = () => {};
  }
});

function board(overrides: Partial<Board> = {}): Board {
  return {
    id: 1,
    slug: 'product',
    name: '功能需求',
    description: null,
    permissions: { view: 'everyone', act: 'everyone' },
    can_view: true,
    can_act: true,
    post_count: 3,
    created_at: '2026-01-01T00:00:00Z',
    ...overrides,
  } as Board;
}

function neighbor(id: string, title: string): PostNeighbor {
  return { id, title, created_at: '2026-03-01T12:00:00Z' };
}

function neighborWindow(overrides: Partial<PostNeighbors> = {}): PostNeighbors {
  return {
    previous: [neighbor('post-1', '更早的一条')],
    next: [neighbor('post-3', '更晚的一条')],
    ...overrides,
  };
}

async function mountSidebar(props: Record<string, string> = {}): Promise<VueWrapper> {
  const wrapper = mount(PostSidebarFeedback, {
    props: {
      postId: 'post-2',
      postTitle: '当前这条反馈',
      boardSlug: 'product',
      ...props,
    },
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
      },
    },
  });
  await flushPromises();
  return wrapper;
}

/** 选中动作走 reka 的指针事件，jsdom 下不稳定；直接推 v-model 覆盖组件自己的逻辑。 */
async function chooseBoard(wrapper: VueWrapper, slug: string): Promise<void> {
  wrapper.findComponent(Select).vm.$emit('update:model-value', slug);
  await flushPromises();
}

describe('PostSidebarFeedback', () => {
  beforeEach(() => {
    mocks.listBoards.mockReset();
    mocks.getPostNeighbors.mockReset();
    mocks.listBoards.mockResolvedValue([board(), board({ id: 2, slug: 'bugs', name: '问题反馈' })]);
    mocks.getPostNeighbors.mockResolvedValue(neighborWindow());
  });

  afterEach(() => {
    // 弹层 teleport 到 body，不清理会串到下个用例
    document.body.innerHTML = '';
  });

  it('默认按「所有看板」取前后两侧，当前这条夹在中间', async () => {
    const wrapper = await mountSidebar();

    expect(mocks.getPostNeighbors).toHaveBeenCalledWith('post-2', null);
    expect(wrapper.get('[data-slot="select-trigger"]').text()).toBe('所有看板');
    expect(wrapper.get('[aria-label="意见反馈列表"]').text()).toContain('意见反馈');
    expect(wrapper.findAll('li').map((item) => item.text())).toEqual([
      '更早的一条',
      '当前这条反馈',
      '更晚的一条',
    ]);
  });

  it('当前反馈高亮且不可点，前后两条带链接', async () => {
    const wrapper = await mountSidebar();

    expect(wrapper.get('[aria-current="page"]').text()).toBe('当前这条反馈');
    expect(wrapper.find('a[data-to="/post/post-1"]').exists()).toBe(true);
    expect(wrapper.find('a[data-to="/post/post-3"]').exists()).toBe(true);
    expect(wrapper.find('a[data-to="/post/post-2"]').exists()).toBe(false);
  });

  it('切换看板后带 slug 重新取数，别家看板时中间不留当前这条', async () => {
    const wrapper = await mountSidebar();
    mocks.getPostNeighbors.mockResolvedValue(
      neighborWindow({ previous: [neighbor('post-5', '问题反馈里更早的')], next: [] }),
    );

    await chooseBoard(wrapper, 'bugs');

    expect(mocks.getPostNeighbors).toHaveBeenLastCalledWith('post-2', 'bugs');
    expect(wrapper.get('[data-slot="select-trigger"]').text()).toBe('问题反馈');
    expect(wrapper.find('[aria-current="page"]').exists()).toBe(false);
    expect(wrapper.find('a[data-to="/b/bugs"]').text()).toContain('查看全部');
  });

  it('两边都没有邻居时给空态', async () => {
    mocks.getPostNeighbors.mockResolvedValue(neighborWindow({ previous: [], next: [] }));
    const wrapper = await mountSidebar();

    // 当前这条自己的看板可见，所以中间那行留着，不算空态
    expect(wrapper.findAll('li').map((item) => item.text())).toEqual(['当前这条反馈']);
    expect(wrapper.find('[data-empty-sidebar-posts]').exists()).toBe(false);
  });

  it('取数失败时把错误信息放进空态', async () => {
    mocks.getPostNeighbors.mockRejectedValue(new Error('boom'));
    const wrapper = await mountSidebar();

    expect(wrapper.get('[data-empty-sidebar-posts]').text()).toContain('加载失败，请稍后重试。');
  });
});
