import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { h } from 'vue';

import { ChartContainer, type ChartConfig } from '@/components/ui/chart';

const config: ChartConfig = {
  posts: { label: '新增反馈', color: 'var(--chart-1)' },
};

describe('ChartContainer', () => {
  it('渲染容器、注入配色变量并透传上下文', () => {
    const wrapper = mount(ChartContainer, {
      props: { config },
      slots: {
        default: ({ id }: { id: string }) => h('span', { 'data-testid': 'slot-id' }, id),
      },
    });

    const container = wrapper.get('[data-slot="chart"]');
    expect(container.attributes('data-chart')).toBe(
      `chart-${wrapper.get('[data-testid="slot-id"]').text()}`,
    );

    // 配色通过内联 <style> 注入，键名来自 config。
    const style = wrapper.get('style').text();
    expect(style).toContain('--color-posts: var(--chart-1)');
    expect(wrapper.html()).toContain('[data-chart=');
  });

  it('config 没有颜色时不注入空 style 节点', () => {
    const wrapper = mount(ChartContainer, {
      props: { config: { posts: { label: '新增反馈' } } },
      slots: { default: () => h('span', 'x') },
    });

    expect(wrapper.find('style').exists()).toBe(false);
  });
});
