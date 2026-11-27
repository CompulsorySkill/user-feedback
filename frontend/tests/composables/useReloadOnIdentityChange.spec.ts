import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import { defineComponent } from 'vue';

import { useReloadOnIdentityChange } from '@/composables/useReloadOnIdentityChange';

const Component = defineComponent({
  setup() {
    useReloadOnIdentityChange(() => reload());
    return () => null;
  },
});

const reload = vi.fn();

describe('useReloadOnIdentityChange', () => {
  it('身份变化事件触发重新拉取', () => {
    const wrapper = mount(Component);

    window.dispatchEvent(new Event('feedback:auth-changed'));
    expect(reload).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('卸载后不再响应，避免离开页面后还打接口', () => {
    reload.mockClear();
    const wrapper = mount(Component);
    wrapper.unmount();

    window.dispatchEvent(new Event('feedback:auth-changed'));
    expect(reload).not.toHaveBeenCalled();
  });
});
