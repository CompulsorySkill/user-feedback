import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';

import type { PostDetail } from '@/api/types';
import PostTimeline from '@/components/PostTimeline.vue';

const stamp = '2026-05-01T12:00:00Z';

function post(overrides: Partial<PostDetail> = {}): PostDetail {
  return {
    id: 'post-1',
    board_slug: 'general',
    board_name: 'General',
    title: '带时间线的反馈',
    excerpt: '',
    status: 'open',
    category: 'planned',
    vote_count: 0,
    comment_count: 0,
    author_name: 'Alice',
    anonymous_name: null,
    is_anonymous: false,
    created_at: stamp,
    updated_at: stamp,
    tags: [],
    board: { id: 1, slug: 'general', name: 'General' },
    content: { type: 'doc', content: [] },
    environment: null,
    can_edit: false,
    can_close: false,
    can_act: true,
    can_manage_category: false,
    can_manage_requirements: false,
    can_reopen: false,
    closed_at: null,
    requirements: [],
    timeline: [
      {
        id: 1,
        event_type: 'created',
        from_status: null,
        to_status: null,
        actor_name: 'Alice',
        created_at: stamp,
      },
      {
        id: 2,
        event_type: 'category_changed',
        from_status: null,
        to_status: 'planned',
        actor_name: 'Admin',
        created_at: stamp,
      },
    ],
    previous: [],
    next: [],
    references: [],
    ...overrides,
  };
}

describe('PostTimeline', () => {
  it('展示编辑事件与修改人', () => {
    const wrapper = mount(PostTimeline, {
      props: {
        post: post({
          timeline: [
            {
              id: 1,
              event_type: 'created',
              from_status: null,
              to_status: null,
              actor_name: '匿名用户',
              created_at: stamp,
            },
            {
              id: 2,
              event_type: 'edited',
              from_status: null,
              to_status: null,
              actor_name: '匿名用户',
              created_at: stamp,
            },
          ],
        }),
      },
    });

    expect(wrapper.text()).toContain('编辑反馈');
    expect(wrapper.text()).toContain('匿名用户 修改');
  });

  it('展示分类事件与修改人', () => {
    const wrapper = mount(PostTimeline, { props: { post: post() } });

    expect(wrapper.text()).toContain('提出反馈');
    expect(wrapper.text()).toContain('分类：已计划');
    expect(wrapper.text()).toContain('Alice 提出');
    expect(wrapper.text()).toContain('Admin 修改分类');
  });

  it('展示作者关闭与重新打开', () => {
    const wrapper = mount(PostTimeline, {
      props: {
        post: post({
          closed_at: stamp,
          can_reopen: true,
          timeline: [
            {
              id: 1,
              event_type: 'closed_by_author',
              from_status: null,
              to_status: null,
              actor_name: 'Alice',
              created_at: stamp,
            },
            {
              id: 2,
              event_type: 'reopened',
              from_status: null,
              to_status: null,
              actor_name: 'Admin',
              created_at: stamp,
            },
          ],
        }),
      },
    });

    expect(wrapper.text()).toContain('作者关闭');
    expect(wrapper.text()).toContain('Alice 关闭了反馈');
    expect(wrapper.text()).toContain('重新打开');
    expect(wrapper.text()).toContain('Admin 重新打开了反馈');
    // 作者关闭时给出说明，管理员侧不再提示「仍可重新打开」。
    expect(wrapper.text()).toContain('关闭这条反馈');
  });

  it('没有事件时给出空态', () => {
    const wrapper = mount(PostTimeline, { props: { post: post({ timeline: [] }) } });

    expect(wrapper.text()).toContain('暂无进度记录');
  });
});
