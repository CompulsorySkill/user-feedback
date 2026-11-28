import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';

import type { BoardSlice } from '@/api/types';
import BoardBreakdownChart from '@/components/BoardBreakdownChart.vue';

function board(slug: string, count: number): BoardSlice {
  return { slug, name: `看板 ${slug}`, count };
}

function mountChart(slices: BoardSlice[], limit?: number) {
  return mount(BoardBreakdownChart, {
    props: limit === undefined ? { slices } : { slices, limit },
  });
}

describe('BoardBreakdownChart', () => {
  it('只画有反馈的看板，并按数量倒序', () => {
    const wrapper = mountChart([board('a', 3), board('b', 12), board('c', 0)]);

    const rows = wrapper.findAll('[data-board-row]');
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain('看板 b');
    expect(rows[1].text()).toContain('看板 a');
  });

  it('默认最多 10 条，超出部分不画', () => {
    const slices = Array.from({ length: 14 }, (_, index) => board(`b${index}`, index + 1));
    const wrapper = mountChart(slices);

    const rows = wrapper.findAll('[data-board-row]');
    expect(rows).toHaveLength(10);
    // 倒序：最大的是 b13（14 条）。
    expect(rows[0].text()).toContain('看板 b13');
  });

  it('limit 可覆盖默认条数', () => {
    const slices = Array.from({ length: 6 }, (_, index) => board(`b${index}`, index + 1));

    expect(mountChart(slices, 3).findAll('[data-board-row]')).toHaveLength(3);
  });

  it('最大值占满宽度，极小值也留可见宽度', () => {
    const wrapper = mountChart([board('big', 200), board('tiny', 1)]);
    const bars = wrapper.findAll('[data-board-row] .bg-muted > span');

    expect(bars[0].attributes('style')).toContain('width: 100%');
    expect(bars[1].attributes('style')).toContain('width: 2%');
  });

  it('没有反馈时不渲染任何条', () => {
    expect(mountChart([board('a', 0)]).findAll('[data-board-row]')).toHaveLength(0);
  });
});
