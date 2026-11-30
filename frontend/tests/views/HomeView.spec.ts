import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h } from 'vue';

import type {
  AnnouncementSummary,
  ChangelogSummary,
  DashboardSummary,
  PostSummary,
} from '@/api/types';

const mocks = vi.hoisted(() => ({ getDashboard: vi.fn() }));

vi.mock('@/api/dashboard', () => ({ getDashboard: mocks.getDashboard }));
vi.mock('vue-router', () => ({
  RouterLink: defineComponent({
    props: ['to'],
    setup:
      (props, { slots }) =>
      () =>
        h('a', { 'data-to': props.to }, slots.default?.()),
  }),
}));

import HomeView from '@/views/HomeView.vue';

function post(overrides: Partial<PostSummary> = {}): PostSummary {
  return {
    id: 'post-1',
    board_slug: 'product',
    board_name: '功能需求',
    title: '导出功能坏了',
    excerpt: '点导出没有反应',
    status: 'open',
    vote_count: 2,
    comment_count: 1,
    author_name: null,
    anonymous_name: null,
    is_anonymous: true,
    created_at: '2026-03-02T12:00:00Z',
    updated_at: '2026-03-02T12:00:00Z',
    tags: [],
    ...overrides,
  };
}

function announcement(overrides: Partial<AnnouncementSummary> = {}): AnnouncementSummary {
  return {
    id: 'a-1',
    title: '维护公告',
    excerpt: '今晚停机维护',
    is_published: true,
    is_pinned: false,
    published_at: '2026-03-03T12:00:00Z',
    author_name: '管理员',
    created_at: '2026-03-03T12:00:00Z',
    updated_at: '2026-03-03T12:00:00Z',
    ...overrides,
  };
}

function changelog(overrides: Partial<ChangelogSummary> = {}): ChangelogSummary {
  return {
    id: 'c-1',
    title: 'v1.0.0',
    excerpt: '首个版本',
    is_published: true,
    published_at: '2026-03-01T12:00:00Z',
    created_at: '2026-03-01T12:00:00Z',
    updated_at: '2026-03-01T12:00:00Z',
    ...overrides,
  };
}

function summary(overrides: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    counts: { posts: 128, unclosed: 73, recent: 11, boards: 4 },
    recent_posts: [post()],
    announcements: [announcement()],
    changelogs: [changelog()],
    ...overrides,
  };
}

function emptySummary(): DashboardSummary {
  return summary({
    counts: { posts: 0, unclosed: 0, recent: 0, boards: 0 },
    recent_posts: [],
    announcements: [],
    changelogs: [],
  });
}

async function mountView() {
  const wrapper = mount(HomeView);
  await flushPromises();
  return wrapper;
}

describe('HomeView 首页统计', () => {
  beforeEach(() => {
    mocks.getDashboard.mockReset();
    mocks.getDashboard.mockResolvedValue(summary());
  });

  it('展示四项统计：反馈总数 / 未关闭 / 近 7 天新增 / 看板数', async () => {
    const wrapper = await mountView();

    const stats = wrapper.findAll('[data-stat]');
    expect(stats.map((item) => item.get('[data-stat-label]').text())).toEqual([
      '反馈总数',
      '未关闭',
      '近 7 天新增',
      '看板数',
    ]);
    expect(stats.map((item) => item.get('[data-stat-value]').text())).toEqual([
      '128',
      '73',
      '11',
      '4',
    ]);
    wrapper.unmount();
  });

  it('不显示投票总数', async () => {
    const wrapper = await mountView();

    expect(wrapper.text()).not.toContain('投票');
    wrapper.unmount();
  });

  it('加载中显示加载行', async () => {
    mocks.getDashboard.mockReturnValue(new Promise(() => {}));
    const wrapper = mount(HomeView);

    expect(wrapper.get('.loading-line').text()).toContain('正在加载首页');
    wrapper.unmount();
  });

  it('请求失败显示一次错误与重试，重试会重新拉取', async () => {
    mocks.getDashboard.mockRejectedValueOnce(new Error('boom'));
    const wrapper = await mountView();

    expect(wrapper.get('.inline-error').exists()).toBe(true);
    expect(wrapper.find('[data-stat]').exists()).toBe(false);

    await wrapper.get('.inline-error button').trigger('click');
    await flushPromises();

    expect(mocks.getDashboard).toHaveBeenCalledTimes(2);
    expect(wrapper.findAll('[data-stat]')).toHaveLength(4);
    wrapper.unmount();
  });

  it('空库时四项都是 0，不出现 NaN 或 undefined', async () => {
    mocks.getDashboard.mockResolvedValue(emptySummary());
    const wrapper = await mountView();

    expect(wrapper.findAll('[data-stat-value]').map((item) => item.text())).toEqual([
      '0',
      '0',
      '0',
      '0',
    ]);
    expect(wrapper.text()).not.toContain('NaN');
    expect(wrapper.text()).not.toContain('undefined');
    wrapper.unmount();
  });
});

describe('HomeView 板块顺序', () => {
  beforeEach(() => {
    mocks.getDashboard.mockReset();
    mocks.getDashboard.mockResolvedValue(summary());
  });

  it('不再有看板板块，公告与更新日志排在最近反馈之上', async () => {
    const wrapper = await mountView();

    expect(wrapper.find('[aria-label="看板"]').exists()).toBe(false);
    expect(wrapper.findAll('[aria-label]').map((item) => item.attributes('aria-label'))).toEqual([
      '站点统计',
      '站内公告',
      '更新日志',
      '最近反馈',
    ]);
    wrapper.unmount();
  });
});

describe('HomeView 公告与更新日志', () => {
  beforeEach(() => {
    mocks.getDashboard.mockReset();
    mocks.getDashboard.mockResolvedValue(summary());
  });

  it('公告置顶优先展示，可点进详情', async () => {
    mocks.getDashboard.mockResolvedValue(
      summary({
        announcements: [
          announcement({ id: 'a-1', title: '置顶公告', is_pinned: true }),
          announcement({ id: 'a-2', title: '新公告' }),
        ],
      }),
    );
    const wrapper = await mountView();

    const items = wrapper.findAll('[data-announcement]');
    expect(items.map((item) => item.get('[data-entry-title]').text())).toEqual([
      '置顶公告',
      '新公告',
    ]);
    expect(items[0]?.get('[data-entry-title]').attributes('data-to')).toBe('/announcements/a-1');
    expect(items[0]?.find('[data-pinned-flag]').exists()).toBe(true);
    wrapper.unmount();
  });

  it('更新日志按接口顺序展示并可点进详情', async () => {
    mocks.getDashboard.mockResolvedValue(
      summary({
        changelogs: [
          changelog({ id: 'c-1', title: 'v1.2.0' }),
          changelog({ id: 'c-2', title: 'v1.1.0' }),
        ],
      }),
    );
    const wrapper = await mountView();

    const items = wrapper.findAll('[data-changelog]');
    expect(items.map((item) => item.get('[data-entry-title]').text())).toEqual([
      'v1.2.0',
      'v1.1.0',
    ]);
    expect(items[1]?.get('[data-entry-title]').attributes('data-to')).toBe('/changelog/c-2');
    wrapper.unmount();
  });

  it('摘要按纯文本渲染，不输出 JSON', async () => {
    mocks.getDashboard.mockResolvedValue(
      summary({ announcements: [announcement({ excerpt: '停机维护一晚' })] }),
    );
    const wrapper = await mountView();

    expect(wrapper.text()).toContain('停机维护一晚');
    expect(wrapper.text()).not.toContain('"type"');
    wrapper.unmount();
  });
});

describe('HomeView 最近反馈', () => {
  beforeEach(() => {
    mocks.getDashboard.mockReset();
    mocks.getDashboard.mockResolvedValue(summary());
  });

  it('跨看板展示并可点进详情', async () => {
    mocks.getDashboard.mockResolvedValue(
      summary({
        recent_posts: [
          post(),
          post({ id: 'post-2', board_slug: 'bugs', board_name: '问题反馈', title: '登录报错' }),
        ],
      }),
    );
    const wrapper = await mountView();

    const cards = wrapper.findAll('[data-slot="compact-post"]');
    expect(cards).toHaveLength(2);
    expect(cards.map((card) => card.get('[data-slot="compact-post-board"]').text())).toEqual([
      '功能需求',
      '问题反馈',
    ]);
    expect(cards[1]?.get('[data-slot="compact-post-title"]').attributes('data-to')).toBe(
      '/post/post-2',
    );
    wrapper.unmount();
  });

  // 首页是概览，不要再铺满配卡片：摘要 / 标签 / 作者 / 投票都留在反馈列表页。
  it('用单行紧凑卡片，不重复摘要与作者', async () => {
    const wrapper = await mountView();

    const card = wrapper.get('[data-slot="compact-post"]');
    expect(card.find('.post-card').exists()).toBe(false);
    expect(card.find('.post-excerpt').exists()).toBe(false);
    expect(card.find('.post-card-foot').exists()).toBe(false);
    expect(card.text()).not.toContain('点导出没有反应');
    // 评论数仍然在紧凑行里（不再带「条评论」文案，靠 title 承担）。
    expect(card.find('[title="1 条评论"]').exists()).toBe(true);
    wrapper.unmount();
  });
});

describe('HomeView 空态', () => {
  beforeEach(() => {
    mocks.getDashboard.mockReset();
    mocks.getDashboard.mockResolvedValue(emptySummary());
  });

  it('没有反馈 / 公告 / 更新日志时各自空态，且不再出现看板空态', async () => {
    const wrapper = await mountView();

    const empties = wrapper.findAll('[data-slot="empty-title"]').map((item) => item.text());
    expect(empties).toEqual(['还没有公告', '还没有更新日志', '还没有反馈']);
    wrapper.unmount();
  });
});

describe('HomeView 身份变化', () => {
  beforeEach(() => {
    mocks.getDashboard.mockReset();
    mocks.getDashboard.mockResolvedValue(summary());
  });

  it('登录 / 退出后重新拉取，避免残留上一个身份的看板与反馈', async () => {
    const wrapper = await mountView();
    expect(mocks.getDashboard).toHaveBeenCalledTimes(1);

    window.dispatchEvent(new Event('feedback:auth-changed'));
    await flushPromises();

    expect(mocks.getDashboard).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });
});
