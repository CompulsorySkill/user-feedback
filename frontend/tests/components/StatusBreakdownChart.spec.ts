import { mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { StatusSlice } from '@/api/types';
import StatusBreakdownChart from '@/components/StatusBreakdownChart.vue';

const slices: StatusSlice[] = [
  { status: 'open', count: 40 },
  { status: 'planned', count: 10 },
  { status: 'in_progress', count: 8 },
  { status: 'completed', count: 2 },
  { status: 'closed', count: 40 },
];

function mountChart(data: StatusSlice[] = slices) {
  return mount(StatusBreakdownChart, { props: { slices: data } });
}

/** jsdom 没有布局：给环图一个 160×160 的方框，让角度换算有得算。 */
beforeEach(() => {
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({
    left: 0,
    width: 160,
    top: 0,
    height: 160,
    right: 160,
    bottom: 160,
    x: 0,
    y: 0,
    toJSON: () => ({}),
  } as DOMRect);
  Object.defineProperty(SVGElement.prototype, 'getComputedTextLength', {
    value: () => 0,
    configurable: true,
  });
});

/** 从环图中心（80,80）向下（y 正方向）偏移一点点，落在第一个分档里。 */
function hoverAt(wrapper: ReturnType<typeof mountChart>, clientX: number, clientY: number) {
  const donut = wrapper.get('.relative.h-40').element;
  donut.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX, clientY }));
}

describe('StatusBreakdownChart', () => {
  it('按后端给的顺序渲染五档，0 也保留在图例里', () => {
    const wrapper = mountChart([
      { status: 'open', count: 1 },
      { status: 'planned', count: 0 },
      { status: 'in_progress', count: 0 },
      { status: 'completed', count: 0 },
      { status: 'closed', count: 0 },
    ]);

    const rows = wrapper.findAll('[data-status-row]');
    expect(rows).toHaveLength(5);
    expect(rows.map((row) => row.get('.text-muted-foreground').text())).toEqual([
      '待处理',
      '已规划',
      '进行中',
      '已完成',
      '已关闭',
    ]);
  });

  it('显示数量与占比，占比按总数四舍五入', () => {
    const wrapper = mountChart();
    const rows = wrapper.findAll('[data-status-row]');

    expect(rows[0].text()).toContain('40');
    expect(rows[0].text()).toContain('40%'); // 40 / 100
    expect(rows[2].text()).toContain('8%');
  });

  it('全部为 0 时不出现 NaN 占比', () => {
    const wrapper = mountChart([
      { status: 'open', count: 0 },
      { status: 'planned', count: 0 },
      { status: 'in_progress', count: 0 },
      { status: 'completed', count: 0 },
      { status: 'closed', count: 0 },
    ]);

    expect(wrapper.text()).not.toContain('NaN');
    expect(wrapper.findAll('[data-status-row]')[0].text()).toContain('0%');
  });
});

describe('StatusBreakdownChart 悬停提示', () => {
  it('悬停弧段显示该档的名称、数量与占比', async () => {
    const wrapper = mountChart();

    // 第一档（待处理 40/100 = 36%）占 0°～144°：从 12 点顺时针偏 30°。
    hoverAt(wrapper, 80 + 60 * Math.sin(Math.PI / 6), 80 - 60 * Math.cos(Math.PI / 6));
    await wrapper.vm.$nextTick();

    const tip = wrapper.get('[data-status-tooltip]');
    expect(tip.text()).toContain('待处理');
    expect(tip.text()).toContain('40');
    expect(tip.text()).toContain('40%');
  });

  it('悬停在另一个弧段时换成对应档位', async () => {
    const wrapper = mountChart();

    // 146°～180° 落在第二档（已规划 10%）：取 160°。
    const rad = (160 * Math.PI) / 180;
    hoverAt(wrapper, 80 + 60 * Math.sin(rad), 80 - 60 * Math.cos(rad));
    await wrapper.vm.$nextTick();

    expect(wrapper.get('[data-status-tooltip]').text()).toContain('已规划');
  });

  it('悬停在环心空洞里不显示提示', async () => {
    const wrapper = mountChart();

    hoverAt(wrapper, 82, 82);
    await wrapper.vm.$nextTick();

    expect(wrapper.find('[data-status-tooltip]').exists()).toBe(false);
  });

  it('移出后提示消失', async () => {
    const wrapper = mountChart();

    hoverAt(wrapper, 80, 20);
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-status-tooltip]').exists()).toBe(true);

    const donut = wrapper.get('.relative.h-40').element;
    donut.dispatchEvent(new MouseEvent('mouseleave'));
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-status-tooltip]').exists()).toBe(false);
  });

  it('全部为 0 时不提供悬停提示', async () => {
    const wrapper = mountChart([
      { status: 'open', count: 0 },
      { status: 'planned', count: 0 },
      { status: 'in_progress', count: 0 },
      { status: 'completed', count: 0 },
      { status: 'closed', count: 0 },
    ]);

    hoverAt(wrapper, 80, 20);
    await wrapper.vm.$nextTick();

    expect(wrapper.find('[data-status-tooltip]').exists()).toBe(false);
  });
});
