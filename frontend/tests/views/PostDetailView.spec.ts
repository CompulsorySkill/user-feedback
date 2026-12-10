import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { PostDetail } from '@/api/types';

const mocks = vi.hoisted(() => ({
  params: { id: 'post-2' },
  getPost: vi.fn(),
  deletePost: vi.fn(),
  push: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: mocks.params }),
  useRouter: () => ({ push: mocks.push }),
  RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
}));
vi.mock('@/api/posts', () => ({ getPost: mocks.getPost, deletePost: mocks.deletePost }));
vi.mock('@/components/CommentSection.vue', () => ({
  default: {
    props: ['postId', 'closed', 'closedHint'],
    template: '<div class="comments-stub" :data-closed="closed" :data-hint="closedHint" />',
  },
}));
vi.mock('@/components/VoteButton.vue', () => ({
  default: {
    props: ['postId', 'initialCount', 'disabled'],
    template: '<button class="vote-stub" :data-disabled="disabled" />',
  },
}));
vi.mock('@/components/PostTimeline.vue', () => ({
  default: { template: '<div class="timeline-stub" />' },
}));
vi.mock('@/components/PostSidebarFeedback.vue', () => ({
  default: {
    props: ['postId'],
    template: '<div class="sidebar-feedback-stub" :data-post="postId" />',
  },
}));
vi.mock('@/components/RichTextRenderer.vue', () => ({
  default: { template: '<div class="rich-stub" />' },
}));
vi.mock('@/components/PostEditor.vue', () => ({ default: { template: '<div />' } }));
vi.mock('@/composables/useConfirm', () => ({ useConfirm: () => async () => true }));

import PostDetailView from '@/views/PostDetailView.vue';

function detail(overrides: Partial<PostDetail> = {}): PostDetail {
  return {
    id: 'post-2',
    board_slug: 'product',
    board_name: '功能建议',
    board: { id: 1, slug: 'product', name: '功能建议' },
    title: '当前这条反馈',
    excerpt: '',
    status: 'open',
    category: null,
    vote_count: 0,
    comment_count: 0,
    author_name: null,
    anonymous_name: null,
    is_anonymous: true,
    created_at: '2026-03-01T12:00:00Z',
    updated_at: '2026-03-01T12:00:00Z',
    tags: [],
    content: { type: 'doc', content: [] },
    environment: null,
    contact: null,
    can_edit: false,
    can_close: false,
    can_act: true,
    timeline: [],
    closed_at: null,
    can_manage_category: false,
    can_manage_requirements: false,
    can_reopen: false,
    requirements: [],
    references: [],
    ...overrides,
  };
}

async function mountView() {
  const pinia = createPinia();
  setActivePinia(pinia);
  const wrapper = mount(PostDetailView, {
    global: {
      plugins: [pinia],
      stubs: {
        TagList: true,
        AuthorTag: true,
        PostCategoryControl: true,
        RelatedRequirements: true,
        CategoryBadge: true,
        // 组件里靠全局注册的 RouterLink，测试里自己替
        RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
      },
    },
  });
  await flushPromises();
  return wrapper;
}

describe('PostDetailView 左侧意见反馈列表', () => {
  beforeEach(() => {
    mocks.getPost.mockReset();
  });

  it('左栏挂载意见反馈列表（自带看板筛选），时间线在右栏', async () => {
    mocks.getPost.mockResolvedValue(detail());
    const wrapper = await mountView();

    const sides = wrapper.findAll('.post-detail-side');
    expect(sides).toHaveLength(2);
    expect(sides[0]!.get('.sidebar-feedback-stub').attributes('data-post')).toBe('post-2');
    expect(sides[1]!.find('.timeline-stub').exists()).toBe(true);
    expect(wrapper.find('.post-detail-main .timeline-stub').exists()).toBe(false);
  });

  it('正文里的引用在末尾列出链接', async () => {
    mocks.getPost.mockResolvedValue(
      detail({ references: [{ id: 'post-9', title: '被引用的反馈' }] }),
    );
    const wrapper = await mountView();

    const section = wrapper.get('.changelog-attachments');
    expect(section.text()).toContain('引用的反馈');
    expect(section.get('a[data-to="/post/post-9"]').text()).toContain('被引用的反馈');
  });

  it('没有引用时不渲染引用区', async () => {
    mocks.getPost.mockResolvedValue(detail());
    const wrapper = await mountView();

    expect(wrapper.find('.changelog-attachments').exists()).toBe(false);
  });

  it('匿名作者拿到 can_edit 时显示编辑入口', async () => {
    mocks.getPost.mockResolvedValue(detail({ can_edit: true }));
    const wrapper = await mountView();

    expect(wrapper.find('a[data-to="/post/post-2/edit"]').exists()).toBe(true);
  });

  it('没有 can_edit 时不显示编辑入口', async () => {
    mocks.getPost.mockResolvedValue(detail());
    const wrapper = await mountView();

    expect(wrapper.find('a[data-to="/post/post-2/edit"]').exists()).toBe(false);
  });

  it('有联系方式时渲染纯文本卡片', async () => {
    mocks.getPost.mockResolvedValue(detail({ contact: '办公电话 010-1234 5678' }));
    const wrapper = await mountView();

    expect(wrapper.text()).toContain('联系方式');
    expect(wrapper.text()).toContain('办公电话 010-1234 5678');
  });

  it('没有联系方式时不渲染该卡片', async () => {
    mocks.getPost.mockResolvedValue(detail({ contact: null }));
    const wrapper = await mountView();

    expect(wrapper.text()).not.toContain('联系方式');
  });

  it('看板不允许参与时禁用投票并提示', async () => {
    mocks.getPost.mockResolvedValue(detail({ can_act: false }));
    const wrapper = await mountView();

    expect(wrapper.get('.vote-stub').attributes('data-disabled')).toBe('true');
    expect(wrapper.text()).toContain('该看板当前不允许你的身份参与');
  });

  it('看板不允许参与时收起评论框并说明原因', async () => {
    mocks.getPost.mockResolvedValue(detail({ can_act: false }));
    const wrapper = await mountView();

    const comments = wrapper.get('.comments-stub');
    expect(comments.attributes('data-closed')).toBe('true');
    expect(comments.attributes('data-hint')).toBe('该看板当前不允许你的身份参与');
  });

  it('反馈关闭时优先提示已关闭', async () => {
    mocks.getPost.mockResolvedValue(detail({ status: 'closed', can_act: true }));
    const wrapper = await mountView();

    expect(wrapper.get('.vote-stub').attributes('data-disabled')).toBe('true');
    expect(wrapper.get('.comments-stub').attributes('data-hint')).toBeUndefined();
  });
});
