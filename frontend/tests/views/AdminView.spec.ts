import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({ path: '/admin/boards' }));

vi.mock('vue-router', () => ({
  useRoute: () => ({
    get path() {
      return mocks.path;
    },
  }),
  RouterLink: {
    props: ['to'],
    template: '<a :data-to="to" v-bind="$attrs"><slot /></a>',
  },
  RouterView: { template: '<div data-test="child" />' },
}));

import AdminView from '@/views/AdminView.vue';

function activeTab(wrapper: ReturnType<typeof mount>): string | undefined {
  return wrapper.find('[aria-current="page"]').attributes('data-to');
}

describe('AdminView', () => {
  it('页面签只有四个分区，并按当前路径高亮', () => {
    mocks.path = '/admin/tags';
    const wrapper = mount(AdminView);

    const tabs = wrapper.findAll('[data-slot="button"]');
    expect(tabs.map((tab) => tab.text())).toEqual(['看板', '标签', '用户', '路线图']);
    expect(activeTab(wrapper)).toBe('/admin/tags');
    expect(wrapper.find('[data-test="child"]').exists()).toBe(true);
  });

  it('路线图的新建 / 编辑页归属路线图页签', () => {
    mocks.path = '/admin/roadmap/new';
    expect(activeTab(mount(AdminView))).toBe('/admin/roadmap');

    mocks.path = '/admin/roadmap/req-1';
    expect(activeTab(mount(AdminView))).toBe('/admin/roadmap');
  });
});
