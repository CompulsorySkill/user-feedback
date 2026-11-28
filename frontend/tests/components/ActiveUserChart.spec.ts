import { mount } from '@vue/test-utils';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import type { ActivePoint, ActiveUserSlice } from '@/api/types';
import ActiveUserChart from '@/components/ActiveUserChart.vue';

const topUsers: ActiveUserSlice[] = [
  { user_id: 1, name: '林小满', actions: 9 },
  { user_id: 2, name: '陈亦', actions: 4 },
];

const points: ActivePoint[] = [
  { date: '2026-05-01', counts: { u1: 1, anonymous: 2 } },
  { date: '2026-05-02', counts: { u2: 1, other: 1 } },
  { date: '2026-05-03', counts: {} },
];

function mountChart() {
  return mount(ActiveUserChart, { props: { points, topUsers } });
}

beforeAll(() => {
  // jsdom 没有布局，也没有 SVG 文本测量：给固定尺寸，让「按位置换算索引」能算出来。
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({
    left: 0,
    width: 300,
    top: 0,
    height: 160,
    right: 300,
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

beforeEach(() => {
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({
    left: 0,
    width: 300,
    top: 0,
    height: 160,
    right: 300,
    bottom: 160,
    x: 0,
    y: 0,
    toJSON: () => ({}),
  } as DOMRect);
});

/** 事件从图表内部冒上来，才能真正验证 capture 阶段接得住。 */
function hover(wrapper: ReturnType<typeof mountChart>, clientX: number) {
  const chart = wrapper.get('[data-slot="chart"]').element;
  chart.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX }));
}

describe('ActiveUserChart 悬停提示', () => {
  it('不悬停时不显示提示', () => {
    const wrapper = mountChart();

    expect(wrapper.find('[data-active-tooltip]').exists()).toBe(false);
    expect(wrapper.find('[data-active-guide]').exists()).toBe(false);
  });

  it('悬停某一天时逐条列出每个图例的数量（含 0）', async () => {
    const wrapper = mountChart();

    // 宽度 300、3 个点：x=150 → 中间那天。
    hover(wrapper, 150);
    await wrapper.vm.$nextTick();

    const tip = wrapper.get('[data-active-tooltip]');
    expect(tip.text()).toContain('5/2');
    const rows = tip.findAll('[data-tooltip-row]');
    // 陈亦当天 1、其他 1；林小满与匿名当天为 0，不占位。
    expect(rows.map((row) => row.get('.tabular-nums').text())).toEqual(['1', '1']);
    expect(wrapper.find('[data-active-guide]').exists()).toBe(true);
  });

  it('当天全员为 0 时只显示日期，不列一排 0', async () => {
    const wrapper = mountChart();

    hover(wrapper, 300);
    await wrapper.vm.$nextTick();

    const tip = wrapper.get('[data-active-tooltip]');
    expect(tip.text()).toContain('5/3');
    expect(tip.findAll('[data-tooltip-row]')).toHaveLength(0);
  });

  it('鼠标移出后提示消失', async () => {
    const wrapper = mountChart();

    hover(wrapper, 10);
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-active-tooltip]').exists()).toBe(true);

    await wrapper.element.dispatchEvent(new MouseEvent('mouseleave'));
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-active-tooltip]').exists()).toBe(false);
  });

  it('靠右时提示翻到左侧，避免溢出卡片', async () => {
    const wrapper = mountChart();

    hover(wrapper, 290);
    await wrapper.vm.$nextTick();

    const anchor = wrapper.get('[data-active-tooltip-anchor]');
    expect(anchor.attributes('style')).toContain('translateX(-100%)');
  });
});
