import { mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { CategorySlice } from '@/api/types';
import CategoryBreakdownChart from '@/components/CategoryBreakdownChart.vue';

const slices: CategorySlice[] = [
  { category: null, count: 40 },
  { category: 'backlog', count: 10 },
  { category: 'planned', count: 8 },
  { category: 'started', count: 2 },
  { category: 'completed', count: 40 },
  { category: 'not_planned', count: 0 },
  { category: 'duplicate', count: 0 },
];

function mountChart(data: CategorySlice[] = slices) {
  return mount(CategoryBreakdownChart, { props: { slices: data } });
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
});

/** 从环图中心（80,80）向外偏移，落在某个角度上。 */
function hoverAt(wrapper: ReturnType<typeof mountChart>, clientX: number, clientY: number) {
  const donut = wrapper.get('.relative.h-40').element;
  donut.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX, clientY }));
}

describe('CategoryBreakdownChart', () => {
  it('按后端给的顺序渲染七档，0 也保留在图例里', () => {
    const wrapper = mountChart();

    const rows = wrapper.findAll('[data-category-row]');
    expect(rows).toHaveLength(7);
    expect(rows.map((row) => row.get('.text-muted-foreground').text())).toEqual([
      '待处理',
      '待排期',
      '已计划',
      '进行中',
      '已完成',
      '不计划',
      '重复',
    ]);
  });

  it('七档按固定顺序循环分配图表色，不会全图一个颜色', () => {
    const wrapper = mountChart();

    const dots = wrapper.findAll('[data-category-row] span[aria-hidden="true"]');
    const backgrounds = dots.map((dot) => dot.attributes('style') ?? '');
    expect(backgrounds[0]).toContain('--chart-1');
    expect(backgrounds[1]).toContain('--chart-2');
    // 7 档只有 5 个色：第 6、7 档回到 chart-1 / chart-2。
    expect(backgrounds[5]).toContain('--chart-1');
    expect(backgrounds[6]).toContain('--chart-2');
    expect(new Set(backgrounds).size).toBe(5);
  });

  it('显示数量与占比，占比按总数四舍五入', () => {
    const wrapper = mountChart();
    const rows = wrapper.findAll('[data-category-row]');

    expect(rows[0].text()).toContain('40');
    expect(rows[0].text()).toContain('40%'); // 40 / 100
    expect(rows[2].text()).toContain('8%');
  });

  it('全部为 0 时不出现 NaN 占比', () => {
    const wrapper = mountChart(slices.map((slice) => ({ ...slice, count: 0 })) as CategorySlice[]);

    expect(wrapper.text()).not.toContain('NaN');
    expect(wrapper.findAll('[data-category-row]')[0].text()).toContain('0%');
  });
});

describe('CategoryBreakdownChart 悬停提示', () => {
  it('悬停弧段显示该档的名称、数量与占比', async () => {
    const wrapper = mountChart();

    // 第一档（待处理 40/100 = 40%）占 0°～144°：从 12 点顺时针偏 30°。
    hoverAt(wrapper, 80 + 60 * Math.sin(Math.PI / 6), 80 - 60 * Math.cos(Math.PI / 6));
    await wrapper.vm.$nextTick();

    const tip = wrapper.get('[data-category-tooltip]');
    expect(tip.text()).toContain('待处理');
    expect(tip.text()).toContain('40');
    expect(tip.text()).toContain('40%');
  });

  it('悬停在另一个弧段时换成对应档位', async () => {
    const wrapper = mountChart();

    // 144°～180° 落在第二档（待排期 10%）：取 160°。
    const rad = (160 * Math.PI) / 180;
    hoverAt(wrapper, 80 + 60 * Math.sin(rad), 80 - 60 * Math.cos(rad));
    await wrapper.vm.$nextTick();

    expect(wrapper.get('[data-category-tooltip]').text()).toContain('待排期');
  });

  it('悬停在环心空洞里不显示提示', async () => {
    const wrapper = mountChart();

    hoverAt(wrapper, 82, 82);
    await wrapper.vm.$nextTick();

    expect(wrapper.find('[data-category-tooltip]').exists()).toBe(false);
  });

  it('移出后提示消失', async () => {
    const wrapper = mountChart();

    hoverAt(wrapper, 80, 20);
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-category-tooltip]').exists()).toBe(true);

    const donut = wrapper.get('.relative.h-40').element;
    donut.dispatchEvent(new MouseEvent('mouseleave'));
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-category-tooltip]').exists()).toBe(false);
  });

  it('全部为 0 时不提供悬停提示', async () => {
    const wrapper = mountChart(slices.map((slice) => ({ ...slice, count: 0 })) as CategorySlice[]);

    hoverAt(wrapper, 80, 20);
    await wrapper.vm.$nextTick();

    expect(wrapper.find('[data-category-tooltip]').exists()).toBe(false);
  });
});
