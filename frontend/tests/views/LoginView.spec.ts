import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuthCapabilities, AuthMe } from '@/api/auth';

const mocks = vi.hoisted(() => ({
  getMe: vi.fn(),
  getAuthCapabilities: vi.fn(),
  ssoLogin: vi.fn(),
  adminLogin: vi.fn(),
  devLogin: vi.fn(),
  replace: vi.fn(async () => {}),
}));

vi.mock('@/api/auth', () => ({
  getMe: mocks.getMe,
  getAuthCapabilities: mocks.getAuthCapabilities,
  ssoLogin: mocks.ssoLogin,
  adminLogin: mocks.adminLogin,
  devLogin: mocks.devLogin,
  refreshSession: vi.fn(),
  logoutSession: vi.fn(),
}));

// 真路由会把懒加载页面拖进来，这里只需要 useRoute 的 query 与 useRouter 的 replace。
vi.mock('vue-router', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    RouterLink: defineComponent({
      props: { to: { type: [String, Object], default: '/' } },
      setup:
        (_, { slots }) =>
        () =>
          h('a', slots.default?.()),
    }),
    useRoute: () => ({ query: {} }),
    useRouter: () => ({ replace: mocks.replace }),
  };
});

import LoginView from '@/views/LoginView.vue';

const anonymous: AuthMe = {
  authenticated: false,
  is_admin: false,
  is_system_admin: false,
  is_anonymous: true,
  user: null,
};

const allCaps: AuthCapabilities = { sso: true, dev_login: true, admin_login: true };

async function mountLogin(caps: Partial<AuthCapabilities> = {}): Promise<ReturnType<typeof mount>> {
  mocks.getAuthCapabilities.mockResolvedValue({ ...allCaps, ...caps });
  mocks.getMe.mockResolvedValue(anonymous);
  const wrapper = mount(LoginView);
  await flushPromises();
  return wrapper;
}

function tabLabels(wrapper: ReturnType<typeof mount>): string[] {
  return wrapper.findAll('[data-slot="tabs-trigger"]').map((tab) => tab.text());
}

beforeEach(() => {
  setActivePinia(createPinia());
  vi.clearAllMocks();
});

describe('LoginView 登录方式页签', () => {
  it('只给出后端能力开启的登录方式', async () => {
    const wrapper = await mountLogin({ dev_login: false });

    expect(tabLabels(wrapper)).toEqual(['SSO 登录', '管理员登录']);
  });

  it('每个页签只渲染自己的表单', async () => {
    const wrapper = await mountLogin();

    // 默认落在 SSO 页签：只有 token 输入框，没有管理员邮箱 / 密码。
    expect(wrapper.find('textarea').exists()).toBe(true);
    expect(wrapper.text()).not.toContain('管理员邮箱');

    await wrapper.findAll('[data-slot="tabs-trigger"]')[1].trigger('mousedown');
    await flushPromises();

    expect(wrapper.find('textarea').exists()).toBe(false);
    expect(wrapper.text()).toContain('管理员邮箱');
    expect(wrapper.text()).toContain('密码');
  });

  it('SSO 关闭时默认落在管理员登录页签', async () => {
    const wrapper = await mountLogin({ sso: false, dev_login: false });

    expect(wrapper.find('[data-slot="tabs-trigger"][data-state="active"]').text()).toBe(
      '管理员登录',
    );
  });

  it('快速登录页签只有邮箱与显示名两个输入', async () => {
    const wrapper = await mountLogin();
    await wrapper.findAll('[data-slot="tabs-trigger"]')[2].trigger('mousedown');
    await flushPromises();

    expect(wrapper.text()).toContain('邮箱');
    expect(wrapper.findAll('[data-slot="input"]')).toHaveLength(2);
  });
});
