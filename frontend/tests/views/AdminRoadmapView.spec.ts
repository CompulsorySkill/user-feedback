import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { AdminUserItem, RequirementSummary } from '@/api/types';

const mocks = vi.hoisted(() => ({
  listRequirements: vi.fn(),
  listAdminUsers: vi.fn(),
  claimRequirement: vi.fn(),
  unclaimRequirement: vi.fn(),
  deleteRequirement: vi.fn(),
  push: vi.fn(async () => {}),
  replace: vi.fn(async () => {}),
  confirm: vi.fn(async () => true),
  route: { name: 'admin-roadmap', params: {}, query: {} } as {
    name: string;
    params: Record<string, string>;
    query: Record<string, string>;
  },
}));

vi.mock('@/api/requirements', () => ({
  listRequirements: mocks.listRequirements,
  claimRequirement: mocks.claimRequirement,
  unclaimRequirement: mocks.unclaimRequirement,
  deleteRequirement: mocks.deleteRequirement,
}));
vi.mock('@/api/users', () => ({ listAdminUsers: mocks.listAdminUsers }));
vi.mock('@/composables/useConfirm', () => ({ useConfirm: () => mocks.confirm }));
vi.mock('vue-router', async () => {
  const { reactive } = await import('vue');
  const route = reactive<{
    name: string;
    params: Record<string, string>;
    query: Record<string, string>;
  }>({ name: 'admin-roadmap', params: {}, query: {} });
  mocks.route = route;
  return {
    useRoute: () => route,
    useRouter: () => ({ push: mocks.push, replace: mocks.replace }),
    RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
  };
});

import AdminRoadmapView from '@/views/AdminRoadmapView.vue';

function requirement(overrides: Partial<RequirementSummary> = {}): RequirementSummary {
  return {
    id: 'req-1',
    title: '支持导出 CSV',
    status: 'planned',
    priority: 'high',
    is_public: false,
    assignees: [],
    post_count: 2,
    started_at: null,
    completed_at: null,
    completed_by_name: null,
    created_at: '2026-03-01T12:00:00Z',
    updated_at: '2026-03-01T12:00:00Z',
    ...overrides,
  };
}

function admin(id: number): AdminUserItem {
  return {
    id,
    email: `a${id}@example.com`,
    display_name: `管理员${id}`,
    role: 'admin',
    is_system_admin: false,
    sso_provider: null,
    post_count: 0,
    comment_count: 0,
    created_at: '2026-03-01T12:00:00Z',
  };
}

function page(items: RequirementSummary[], next: string | null = null) {
  return { items, next_cursor: next };
}

async function mountView() {
  setActivePinia(createPinia());
  const wrapper = mount(AdminRoadmapView, {
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
      },
    },
  });
  await flushPromises();
  return wrapper;
}

describe('AdminRoadmapView', () => {
  beforeEach(() => {
    mocks.listRequirements.mockReset();
    mocks.listAdminUsers.mockReset();
    mocks.claimRequirement.mockReset();
    mocks.unclaimRequirement.mockReset();
    mocks.deleteRequirement.mockReset();
    mocks.replace.mockClear();
    mocks.push.mockClear();
    mocks.confirm.mockClear();
    mocks.route.name = 'admin-roadmap';
    mocks.route.params = {};
    mocks.route.query = {};
    mocks.listAdminUsers.mockResolvedValue({ items: [admin(1)], next_cursor: null });
  });

  it('首屏按三栏渲染，未筛选时不带任何过滤参数', async () => {
    mocks.listRequirements.mockResolvedValue(
      page([requirement(), requirement({ id: 'req-2', title: '在做的事', status: 'started' })]),
    );

    const wrapper = await mountView();

    expect(mocks.listRequirements).toHaveBeenCalledTimes(1);
    expect(mocks.listRequirements.mock.calls[0][0]).toMatchObject({
      limit: 30,
      priority: null,
      assignee: 'any',
      isPublic: null,
      q: null,
    });
    // 三栏本来就是按状态分的，再给一个状态筛选只会让人以为列表被截断了。
    expect(wrapper.find('[aria-label="按状态筛选"]').exists()).toBe(false);
    expect(wrapper.findAll('[data-requirement-card]')).toHaveLength(2);
    expect(wrapper.find('[data-requirement-board]').exists()).toBe(true);
    expect(wrapper.text()).toContain('进行中 · 1');
  });

  it('列表视图由 URL 的 view=list 决定', async () => {
    mocks.route.query = { view: 'list' };
    mocks.listRequirements.mockResolvedValue(page([requirement(), requirement({ id: 'r2' })]));

    const wrapper = await mountView();

    expect(wrapper.find('[data-requirement-board]').exists()).toBe(false);
    expect(wrapper.findAll('[data-requirement-row]')).toHaveLength(2);
  });

  it('筛选会映射成接口参数并丢弃旧游标', async () => {
    mocks.listRequirements.mockResolvedValue(page([requirement()]));

    const wrapper = await mountView();
    await wrapper.find('input[aria-label="搜索需求项"]').setValue('导出');
    await wrapper.find('input[aria-label="搜索需求项"]').trigger('keydown.enter');
    await flushPromises();

    expect(mocks.listRequirements).toHaveBeenLastCalledWith(expect.objectContaining({ q: '导出' }));
    expect(mocks.listRequirements.mock.calls.at(-1)?.[0]).not.toHaveProperty('before');
  });

  it('认领已指派的项会调退出，未指派会调认领', async () => {
    mocks.listRequirements.mockResolvedValue(
      page([
        requirement({ id: 'mine', assignees: [{ user_id: 1, name: '管理员1' }] }),
        requirement({ id: 'free' }),
      ]),
    );
    mocks.claimRequirement.mockResolvedValue(requirement({ id: 'free' }));
    mocks.unclaimRequirement.mockResolvedValue(requirement({ id: 'mine' }));

    setActivePinia(createPinia());
    const { useAuthStore } = await import('@/stores/auth');
    const auth = useAuthStore();
    auth.me = {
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

    const wrapper = mount(AdminRoadmapView, {
      global: {
        stubs: {
          RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
        },
      },
    });
    await flushPromises();

    const exits = wrapper.findAll('button').filter((b) => b.text() === '退出');
    expect(exits).toHaveLength(1);
    await exits[0].trigger('click');
    await flushPromises();
    expect(mocks.unclaimRequirement).toHaveBeenCalledWith('mine');

    const claims = wrapper.findAll('button').filter((b) => b.text() === '认领');
    await claims[0].trigger('click');
    await flushPromises();
    expect(mocks.claimRequirement).toHaveBeenCalledWith('free');
  });

  it('删除走确认弹窗，确认后才调接口', async () => {
    mocks.listRequirements.mockResolvedValue(page([requirement({ is_public: true })]));
    mocks.deleteRequirement.mockResolvedValue(undefined);

    const wrapper = await mountView();
    const deleteButton = wrapper.findAll('button').find((b) => b.text().includes('删除'));
    expect(deleteButton).toBeDefined();

    await deleteButton?.trigger('click');
    await flushPromises();

    expect(mocks.confirm).toHaveBeenCalledWith(
      expect.objectContaining({ title: expect.stringContaining('支持导出 CSV') }),
    );
    expect(mocks.deleteRequirement).toHaveBeenCalledWith('req-1');
  });

  it('空列表给出可操作的文案', async () => {
    mocks.route.query = { view: 'list' };
    mocks.listRequirements.mockResolvedValue(page([]));

    const wrapper = await mountView();

    expect(wrapper.find('[data-empty-requirements]').exists()).toBe(true);
    expect(wrapper.text()).toContain('还没有需求项');
  });

  it('点卡片的编辑按钮跳编辑路由，由弹窗接管', async () => {
    mocks.listRequirements.mockResolvedValue(page([requirement()]));

    const wrapper = await mountView();
    const edit = wrapper.findAll('button').find((button) => button.text() === '编辑');
    expect(edit).toBeDefined();

    await edit?.trigger('click');

    expect(mocks.push).toHaveBeenCalledWith({
      name: 'admin-roadmap-edit',
      params: { id: 'req-1' },
    });
  });

  it('新建按钮跳新建路由，路由命中时打开弹窗', async () => {
    mocks.listRequirements.mockResolvedValue(page([requirement()]));

    const wrapper = await mountView();
    // 未命中新建 / 编辑路由时弹窗不渲染内容。
    expect(wrapper.find('[aria-label="需求项状态"]').exists()).toBe(false);

    const create = wrapper.findAll('button').find((button) => button.text().includes('新建需求项'));
    await create?.trigger('click');
    expect(mocks.push).toHaveBeenCalledWith({ name: 'admin-roadmap-new', query: {} });
  });
});
