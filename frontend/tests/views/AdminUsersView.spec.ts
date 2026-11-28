import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '@/api/client';
import type { AdminUserItem } from '@/api/types';
import { useAuthStore } from '@/stores/auth';

const mocks = vi.hoisted(() => ({
  listAdminUsers: vi.fn(),
  updateAdminUserRole: vi.fn(),
  confirm: vi.fn(),
}));

vi.mock('@/api/users', async () => {
  const actual = await vi.importActual<typeof import('@/api/users')>('@/api/users');
  return {
    ...actual,
    listAdminUsers: mocks.listAdminUsers,
    updateAdminUserRole: mocks.updateAdminUserRole,
  };
});

vi.mock('@/composables/useConfirm', () => ({
  useConfirm: () => mocks.confirm,
}));

import AdminUsersView from '@/views/AdminUsersView.vue';

function user(overrides: Partial<AdminUserItem> = {}): AdminUserItem {
  return {
    id: 1,
    email: 'alice@example.com',
    display_name: 'Alice',
    role: 'user',
    is_system_admin: false,
    sso_provider: 'sso',
    post_count: 2,
    comment_count: 1,
    created_at: '2026-03-01T12:00:00Z',
    ...overrides,
  };
}

function signInAs(systemAdmin: boolean): void {
  const auth = useAuthStore();
  auth.me = {
    authenticated: true,
    is_admin: true,
    is_system_admin: systemAdmin,
    is_anonymous: false,
    user: {
      id: 100,
      email: systemAdmin ? 'boss@example.com' : 'admin@example.com',
      display_name: '自我',
      role: systemAdmin ? 'system_admin' : 'admin',
    },
  };
}

function findButton(wrapper: ReturnType<typeof mount>, label: string) {
  return wrapper.findAll('button').find((btn) => btn.text().includes(label));
}

describe('AdminUsersView 用户目录', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    mocks.listAdminUsers.mockReset();
    mocks.updateAdminUserRole.mockReset();
    mocks.confirm.mockReset();
    mocks.confirm.mockResolvedValue(true);
    signInAs(true);
  });

  it('首屏加载用户并显示反馈 / 评论计数', async () => {
    mocks.listAdminUsers.mockResolvedValue({
      items: [user({ role: 'admin' })],
      next_cursor: null,
    });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    expect(mocks.listAdminUsers).toHaveBeenCalledWith(
      expect.objectContaining({ limit: 30, q: null, role: null }),
    );
    expect(wrapper.text()).toContain('alice@example.com');
    expect(wrapper.text()).toContain('2 反馈 · 1 评论');
    expect(wrapper.text()).toContain('ADMIN');
  });

  it('搜索时丢弃旧游标并从第一页重新加载', async () => {
    mocks.listAdminUsers
      .mockResolvedValueOnce({ items: [user()], next_cursor: '1' })
      .mockResolvedValue({
        items: [user({ id: 9, email: 'bob@example.com' })],
        next_cursor: null,
      });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    await wrapper.find('input[type="search"]').setValue('bob');
    await wrapper.find('form').trigger('submit');
    await flushPromises();

    const lastCall = mocks.listAdminUsers.mock.calls.at(-1)?.[0];
    expect(lastCall).toMatchObject({ q: 'bob' });
    expect(lastCall).not.toHaveProperty('before_id');
    expect(wrapper.text()).toContain('bob@example.com');
    expect(wrapper.text()).not.toContain('alice@example.com');
  });

  it('加载更多带上游标并去重', async () => {
    mocks.listAdminUsers
      .mockResolvedValueOnce({ items: [user()], next_cursor: '1' })
      .mockResolvedValueOnce({
        items: [user(), user({ id: 2, email: 'bob@example.com' })],
        next_cursor: null,
      });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    await wrapper.find('.load-more button').trigger('click');
    await flushPromises();

    expect(mocks.listAdminUsers.mock.calls.at(-1)?.[0]).toMatchObject({ before_id: 1 });
    expect(wrapper.findAll('.admin-item')).toHaveLength(2);
  });

  it('系统管理员提升用户后原地更新该行', async () => {
    mocks.listAdminUsers.mockResolvedValue({ items: [user()], next_cursor: null });
    mocks.updateAdminUserRole.mockResolvedValue(user({ role: 'admin' }));
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    await findButton(wrapper, '提升为管理员')!.trigger('click');
    await flushPromises();

    expect(mocks.confirm).toHaveBeenCalledWith(
      expect.objectContaining({ title: expect.stringContaining('提升为管理员') }),
    );
    expect(mocks.updateAdminUserRole).toHaveBeenCalledWith(1, 'admin');
    expect(wrapper.text()).toContain('ADMIN');
    expect(findButton(wrapper, '降级为普通用户')).toBeTruthy();
  });

  it('取消确认时不发请求', async () => {
    mocks.listAdminUsers.mockResolvedValue({ items: [user()], next_cursor: null });
    mocks.confirm.mockResolvedValue(false);
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    await findButton(wrapper, '提升为管理员')!.trigger('click');
    await flushPromises();

    expect(mocks.updateAdminUserRole).not.toHaveBeenCalled();
  });

  it('目标是系统管理员时显示 409 提示', async () => {
    mocks.listAdminUsers.mockResolvedValue({
      items: [user({ role: 'admin' })],
      next_cursor: null,
    });
    mocks.updateAdminUserRole.mockRejectedValue(
      new ApiError(409, 'CANNOT_CHANGE_SYSTEM_ADMIN', '系统管理员不可更改'),
    );
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    await findButton(wrapper, '降级为普通用户')!.trigger('click');
    await flushPromises();

    expect(wrapper.text()).toContain('系统管理员由 ADMIN_EMAILS 指定');
  });

  it('普通管理员看不到角色操作按钮', async () => {
    signInAs(false);
    mocks.listAdminUsers.mockResolvedValue({
      items: [user(), user({ id: 2, email: 'bob@example.com', role: 'admin' })],
      next_cursor: null,
    });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    expect(wrapper.text()).not.toContain('提升为管理员');
    expect(wrapper.text()).not.toContain('降级为普通用户');
    expect(wrapper.text()).toContain('仅系统管理员');
  });

  it('系统管理员所在行只显示标记，不显示操作按钮', async () => {
    mocks.listAdminUsers.mockResolvedValue({
      items: [
        user({
          id: 5,
          email: 'boss@example.com',
          role: 'system_admin',
          is_system_admin: true,
        }),
      ],
      next_cursor: null,
    });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    expect(wrapper.text()).toContain('SYSTEM ADMIN');
    expect(wrapper.text()).toContain('由环境变量指定');
    expect(wrapper.text()).not.toContain('降级为普通用户');
  });
});

describe('AdminUsersView 空态', () => {
  it('没有用户时走统一 Empty 空态', async () => {
    mocks.listAdminUsers.mockResolvedValue({ items: [], next_cursor: null });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    const empty = wrapper.get('[data-empty-users]');
    expect(empty.attributes('data-slot')).toBe('empty');
    expect(empty.text()).toContain('还没有登录过的用户');
  });

  it('搜索无结果时文案带上关键词', async () => {
    mocks.listAdminUsers.mockResolvedValue({ items: [], next_cursor: null });
    const wrapper = mount(AdminUsersView);
    await flushPromises();

    await wrapper.get('input[type="search"], input').setValue('someone');
    const form = wrapper.get('form');
    await form.trigger('submit');
    await flushPromises();

    expect(wrapper.get('[data-empty-users]').text()).toContain('没有找到匹配「someone」的用户');
  });
});
