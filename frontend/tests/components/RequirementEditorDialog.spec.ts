import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { PostDetail, RequirementDetail } from '@/api/types';

const mocks = vi.hoisted(() => ({
  getPost: vi.fn(),
  getRequirement: vi.fn(),
  createRequirement: vi.fn(),
  updateRequirement: vi.fn(),
  setRequirementAssignees: vi.fn(),
  setRequirementPosts: vi.fn(),
  setRequirementStatus: vi.fn(),
  listAdminUsers: vi.fn(),
  listAllPosts: vi.fn(),
  confirm: vi.fn(async () => true),
}));

vi.mock('@/api/posts', () => ({ getPost: mocks.getPost }));
vi.mock('@/api/boards', () => ({ listAllPosts: mocks.listAllPosts }));
vi.mock('@/api/users', () => ({ listAdminUsers: mocks.listAdminUsers }));
vi.mock('@/api/requirements', () => ({
  getRequirement: mocks.getRequirement,
  createRequirement: mocks.createRequirement,
  updateRequirement: mocks.updateRequirement,
  setRequirementAssignees: mocks.setRequirementAssignees,
  setRequirementPosts: mocks.setRequirementPosts,
  setRequirementStatus: mocks.setRequirementStatus,
}));
vi.mock('@/composables/useConfirm', () => ({ useConfirm: () => mocks.confirm }));
vi.mock('vue-router', () => ({
  RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
}));
vi.mock('@/components/PostEditor.vue', () => ({
  default: {
    props: ['scope', 'placeholder'],
    template: '<div class="editor-stub" />',
  },
}));

import RequirementEditorDialog from '@/components/RequirementEditorDialog.vue';

function post(overrides: Partial<PostDetail> = {}): PostDetail {
  return {
    id: 'post-1',
    board_slug: 'product',
    board_name: '功能需求',
    title: '希望支持导出',
    excerpt: '',
    status: 'open',
    category: null,
    vote_count: 0,
    comment_count: 0,
    author_name: null,
    anonymous_name: null,
    is_anonymous: false,
    created_at: '2026-03-01T12:00:00Z',
    updated_at: '2026-03-01T12:00:00Z',
    tags: [],
    content: { type: 'doc', content: [] },
    can_manage_requirements: true,
    requirements: [],
    ...overrides,
  } as PostDetail;
}

function requirement(overrides: Partial<RequirementDetail> = {}): RequirementDetail {
  return {
    id: 'req-1',
    title: '支持导出 CSV',
    status: 'planned',
    priority: 'high',
    is_public: false,
    assignees: [{ user_id: 1, name: '管理员1' }],
    post_count: 1,
    started_at: null,
    completed_at: null,
    completed_by_name: null,
    created_at: '2026-03-01T12:00:00Z',
    updated_at: '2026-03-01T12:00:00Z',
    content: null,
    posts: [
      {
        post_id: 'post-1',
        title: '希望支持导出',
        board_slug: 'product',
        board_name: '功能需求',
        category: null,
        status: 'open',
        created_at: '2026-03-01T12:00:00Z',
      },
    ],
    ...overrides,
  };
}

function mountDialog(props: Record<string, unknown>, open = true) {
  return mount(RequirementEditorDialog, {
    props: { open, requirementId: null, ...props },
    // 弹窗内容 teleport 到 body，只能从 document 取。
    attachTo: document.body,
  });
}

function buttonByText(label: string): HTMLButtonElement {
  const target = [...document.querySelectorAll('button')].find(
    (btn) => btn.textContent?.trim() === label,
  );
  if (!target) throw new Error(`找不到按钮：${label}`);
  return target as HTMLButtonElement;
}

function titleInput(): HTMLInputElement {
  const input = document.querySelector<HTMLInputElement>('input[placeholder="需求项标题"]');
  if (!input) throw new Error('找不到标题输入框');
  return input;
}

describe('RequirementEditorDialog', () => {
  beforeEach(() => {
    for (const mock of Object.values(mocks)) mock.mockReset();
    mocks.confirm.mockResolvedValue(true);
    mocks.listAdminUsers.mockResolvedValue({
      items: [
        {
          id: 1,
          email: 'admin@example.com',
          display_name: '管理员1',
          role: 'admin',
          is_system_admin: false,
          sso_provider: null,
          post_count: 0,
          comment_count: 0,
          created_at: '2026-03-01T12:00:00Z',
        },
      ],
      next_cursor: null,
    });
    mocks.setRequirementPosts.mockResolvedValue(requirement());
  });

  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('从反馈「提取为需求项」时预填标题并带上这条反馈', async () => {
    mocks.getPost.mockResolvedValue(post());
    mocks.createRequirement.mockResolvedValue(requirement());

    const wrapper = mountDialog({ prefillPostId: 'post-1' });
    await flushPromises();

    expect(titleInput().value).toBe('希望支持导出');
    expect(document.body.textContent).toContain('希望支持导出');

    buttonByText('创建').click();
    await flushPromises();

    expect(mocks.createRequirement).toHaveBeenCalledWith(
      expect.objectContaining({ title: '希望支持导出', post_ids: ['post-1'] }),
    );
    expect(wrapper.emitted('saved')).toBeTruthy();
    wrapper.unmount();
  });

  it('编辑时载入现有字段，保存走主字段 + 指派 + 关联（全量替换）', async () => {
    mocks.getRequirement.mockResolvedValue(requirement());
    mocks.updateRequirement.mockResolvedValue(requirement({ title: '导出 CSV' }));
    mocks.setRequirementAssignees.mockResolvedValue(requirement());

    const wrapper = mountDialog({ requirementId: 'req-1' });
    await flushPromises();

    expect(mocks.getRequirement).toHaveBeenCalledWith('req-1');
    expect(titleInput().value).toBe('支持导出 CSV');
    expect(document.body.textContent).toContain('管理员1');

    titleInput().value = '导出 CSV';
    titleInput().dispatchEvent(new Event('input'));
    await flushPromises();

    buttonByText('保存').click();
    await flushPromises();

    expect(mocks.updateRequirement).toHaveBeenCalledWith(
      'req-1',
      expect.objectContaining({ title: '导出 CSV' }),
    );
    expect(mocks.setRequirementAssignees).toHaveBeenCalledWith('req-1', { user_ids: [1] });
    expect(mocks.setRequirementPosts).toHaveBeenCalledWith('req-1', ['post-1']);
    expect(wrapper.emitted('saved')).toBeTruthy();
    wrapper.unmount();
  });

  it('关掉时不加载也不发请求', async () => {
    const wrapper = mountDialog({ requirementId: 'req-1' }, false);
    await flushPromises();

    expect(mocks.getRequirement).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
