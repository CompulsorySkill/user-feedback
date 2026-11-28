import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';

import ActiveUserTooltip from '@/components/ActiveUserTooltip.vue';

const rows = [
  { key: 'u1', name: '林小满', color: 'var(--chart-1)' },
  { key: 'u2', name: '陈亦', color: 'var(--chart-2)' },
  { key: 'anonymous', name: '匿名', color: 'var(--muted-foreground)' },
  { key: 'other', name: '其他', color: 'var(--border)' },
];

describe('ActiveUserTooltip', () => {
  it('只列当天有人的项，0 不占位', () => {
    const wrapper = mount(ActiveUserTooltip, {
      props: {
        payload: { date: '2026-05-01', u1: 1, u2: 0, anonymous: 3 },
        rows,
        label: '5/1',
      },
    });

    expect(wrapper.text()).toContain('5/1');
    const items = wrapper.findAll('[data-tooltip-row]');
    expect(items.map((item) => item.text())).toEqual([
      expect.stringContaining('林小满'),
      expect.stringContaining('匿名'),
    ]);
    expect(items.map((item) => item.get('.tabular-nums').text())).toEqual(['1', '3']);
    expect(wrapper.text()).not.toContain('陈亦');
  });

  it('全部为 0 时只留日期', () => {
    const wrapper = mount(ActiveUserTooltip, {
      props: { payload: { date: '2026-05-02' }, rows, label: '5/2' },
    });

    expect(wrapper.text()).toContain('5/2');
    expect(wrapper.findAll('[data-tooltip-row]')).toHaveLength(0);
    expect(wrapper.text()).not.toContain('undefined');
  });
});
