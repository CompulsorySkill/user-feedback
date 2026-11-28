import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { AdminTaskItem, Board } from '@/api/types';
import { Select } from '@/components/ui/select';

const mocks = vi.hoisted(() => ({
  listAdminTasks: vi.fn(),
  listBoards: vi.fn(),
}));

vi.mock('@/api/adminTasks', () => ({ listAdminTasks: mocks.listAdminTasks }));
vi.mock('@/api/boards', () => ({ listBoards: mocks.listBoards }));

import AdminTasksView from '@/views/AdminTasksView.vue';

// RouterLink 在测试里换成同构 <a>，用 data-to 定位链接
const RouterLinkStub = { props: ['to'], template: '<a :data-to="to"><slot /></a>' };

/** 筛选下拉在模板里的顺序：范围 / 任务状态 / 反馈状态 / 看板。 */
const SELECT = { scope: 0, taskState: 1, closed: 2, board: 3 } as const;

function board(overrides: Partial<Board> = {}): Board {
  return {
    id: 1,
    slug: 'product',
    name: '功能需求',
    description: null,
    permissions: { view: 'anonymous', act: 'anonymous' },
    can_view: true,
    can_act: true,
    post_count: 3,
    created_at: '2026-03-01T12:00:00Z',
    ...overrides,
  };
}

function task(overrides: Partial<AdminTaskItem> = {}): AdminTaskItem {
  return {
    post_id: 'post-1',
    title: '导出功能坏了',
    board_slug: 'product',
    board_name: '功能需求',
    status: 'open',
    mentioned_at: '2026-03-01T12:00:00Z',
    task_state: 'pending',
    assignee_name: null,
    accepted_at: null,
    completed_at: null,
    ...overrides,
  };
}

describe('AdminTasksView 任务面板', () => {
  beforeEach(() => {
    mocks.listAdminTasks.mockReset();
    mocks.listBoards.mockReset();
    mocks.listBoards.mockResolvedValue([board()]);
    document.body.innerHTML = '';
  });

  it('首屏默认只看与我相关且未关闭的反馈，并链接到详情', async () => {
    mocks.listAdminTasks.mockResolvedValue({ items: [task()], next_cursor: null });
    const wrapper = mount(AdminTasksView, {
      global: { stubs: { RouterLink: RouterLinkStub } },
    });
    await flushPromises();

    expect(mocks.listAdminTasks).toHaveBeenCalledWith(
      expect.objectContaining({
        limit: 30,
        scope: 'mine',
        includeClosed: false,
        taskState: null,
        board: null,
      }),
    );
    expect(wrapper.text()).toContain('导出功能坏了');
    expect(wrapper.text()).toContain('功能需求');
    expect(wrapper.text()).toContain('待接受');
    expect(wrapper.text()).toContain('无人接受');
    expect(wrapper.find('a[data-to="/post/post-1"]').exists()).toBe(true);
  });

  it('已完成的任务显示接受人', async () => {
    mocks.listAdminTasks.mockResolvedValue({
      items: [
        task({
          task_state: 'done',
          assignee_name: 'Alice',
          accepted_at: '2026-03-02T12:00:00Z',
          completed_at: '2026-03-03T12:00:00Z',
        }),
      ],
      next_cursor: null,
    });
    const wrapper = mount(AdminTasksView);
    await flushPromises();

    expect(wrapper.text()).toContain('已完成');
    expect(wrapper.text()).toContain('Alice');
  });

  it('切到全部任务时发送 scope=all，未提及我的行标「未提及我」', async () => {
    mocks.listAdminTasks
      .mockResolvedValueOnce({ items: [task()], next_cursor: 'cursor-1' })
      .mockResolvedValue({
        items: [task({ mentioned_at: null })],
        next_cursor: null,
      });
    const wrapper = mount(AdminTasksView);
    await flushPromises();

    wrapper.findAllComponents(Select)[SELECT.scope]!.vm.$emit('update:model-value', 'all');
    await flushPromises();

    const lastCall = mocks.listAdminTasks.mock.calls.at(-1)?.[0];
    expect(lastCall).toMatchObject({ scope: 'all', includeClosed: false });
    expect(lastCall).not.toHaveProperty('before');
    expect(wrapper.text()).toContain('未提及我');
  });

  it('打开「全部状态」后带上 include_closed', async () => {
    mocks.listAdminTasks.mockResolvedValue({ items: [], next_cursor: null });
    const wrapper = mount(AdminTasksView);
    await flushPromises();

    wrapper.findAllComponents(Select)[SELECT.closed]!.vm.$emit('update:model-value', 'all');
    await flushPromises();

    expect(mocks.listAdminTasks.mock.calls.at(-1)?.[0]).toMatchObject({ includeClosed: true });
  });

  it('切换任务状态筛选时丢弃旧游标并重新加载', async () => {
    mocks.listAdminTasks
      .mockResolvedValueOnce({ items: [task()], next_cursor: 'cursor-1' })
      .mockResolvedValue({ items: [], next_cursor: null });
    const wrapper = mount(AdminTasksView);
    await flushPromises();

    wrapper.findAllComponents(Select)[SELECT.taskState]!.vm.$emit('update:model-value', 'done');
    await flushPromises();

    const lastCall = mocks.listAdminTasks.mock.calls.at(-1)?.[0];
    expect(lastCall).toMatchObject({ taskState: 'done' });
    expect(lastCall).not.toHaveProperty('before');
    expect(wrapper.text()).toContain('没有符合当前筛选条件');
  });

  it('按看板筛选时带上 board 参数', async () => {
    mocks.listAdminTasks.mockResolvedValue({ items: [], next_cursor: null });
    const wrapper = mount(AdminTasksView);
    await flushPromises();

    wrapper.findAllComponents(Select)[SELECT.board]!.vm.$emit('update:model-value', 'product');
    await flushPromises();

    expect(mocks.listAdminTasks.mock.calls.at(-1)?.[0]).toMatchObject({ board: 'product' });
  });

  it('重置把范围与反馈状态恢复默认', async () => {
    mocks.listAdminTasks.mockResolvedValue({ items: [], next_cursor: null });
    const wrapper = mount(AdminTasksView);
    await flushPromises();

    wrapper.findAllComponents(Select)[SELECT.scope]!.vm.$emit('update:model-value', 'all');
    wrapper.findAllComponents(Select)[SELECT.closed]!.vm.$emit('update:model-value', 'all');
    await flushPromises();

    const reset = wrapper.findAll('button').find((button) => button.text().includes('重置'));
    expect(reset).toBeTruthy();
    await reset!.trigger('click');
    await flushPromises();

    expect(mocks.listAdminTasks.mock.calls.at(-1)?.[0]).toMatchObject({
      scope: 'mine',
      includeClosed: false,
    });
  });
});
