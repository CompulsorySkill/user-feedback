<script setup lang="ts">
import { VisAxis, VisStackedBar, VisXYContainer } from '@unovis/vue';
import { computed, ref } from 'vue';

import type { ActivePoint, ActiveUserSlice } from '@/api/types';
import ActiveUserTooltip from '@/components/ActiveUserTooltip.vue';
import { ChartContainer, type ChartConfig } from '@/components/ui/chart';
import { formatDayLabel } from '@/utils/stats';

const props = defineProps<{
  points: ActivePoint[];
  topUsers: ActiveUserSlice[];
}>();

/** 图例顺序 = 系列顺序：Top 5 各一色，匿名用灰，其他用边框色（不抢视觉）。 */
const keys = computed(() => [
  ...props.topUsers.map((user) => ({ key: `u${user.user_id}`, name: user.name })),
  { key: 'anonymous', name: '匿名' },
  { key: 'other', name: '其他' },
]);

function colorFor(key: string, index: number): string {
  if (key === 'anonymous') return 'var(--muted-foreground)';
  if (key === 'other') return 'var(--border)';
  return `var(--chart-${(index % 5) + 1})`;
}

const legendRows = computed(() =>
  keys.value.map((item, index) => ({
    key: item.key,
    name: item.name,
    color: colorFor(item.key, index),
  })),
);

const chartConfig = computed<ChartConfig>(() =>
  Object.fromEntries(
    legendRows.value.map((row) => [row.key, { label: row.name, color: row.color }]),
  ),
);

/**
 * 摊平成 `{date, u1, anonymous, other}`：unovis 每个系列要一个 y 访问器，
 * 悬停时也直接拿这一份做 payload。
 */
type FlatPoint = Record<string, number | string>;
const series = computed<FlatPoint[]>(() =>
  props.points.map((point) => ({ ...point.counts, date: point.date })),
);

const accessorFor = (key: string) => (point: FlatPoint) => Number(point[key] ?? 0);

const x = (_point: FlatPoint, index: number) => index;
const yAccessors = computed(() => keys.value.map((item) => accessorFor(item.key)));
const colors = computed(() => keys.value.map((item, index) => colorFor(item.key, index)));
const labelFor = (value: number | Date) => formatDayLabel(props.points[Number(value)]?.date ?? '');

/**
 * 自己实现悬停提示：unovis 1.8 的 `VisCrosshair` 在函数模板下始终渲染空内容
 * （三张图的 tooltip 容器都是空的），而且它会把值为 0 的系列整行吞掉。
 */
const wrapper = ref<HTMLElement | null>(null);
const activeIndex = ref<number | null>(null);
const anchor = ref(0);

function onMove(event: MouseEvent): void {
  const box = wrapper.value?.getBoundingClientRect();
  const count = series.value.length;
  if (!box || count === 0) return;
  const ratio = (event.clientX - box.left) / box.width;
  const index = Math.min(count - 1, Math.max(0, Math.round(ratio * (count - 1))));
  activeIndex.value = index;
  anchor.value = Math.min(Math.max(event.clientX - box.left, 0), box.width);
}

function onLeave(): void {
  activeIndex.value = null;
}

const activePoint = computed(() =>
  activeIndex.value === null ? null : series.value[activeIndex.value],
);
const activeLabel = computed(() => (activeIndex.value === null ? '' : labelFor(activeIndex.value)));
/** tooltip 贴边时翻到左边，避免超出卡片。 */
const flip = computed(
  () => wrapper.value !== null && anchor.value > wrapper.value.clientWidth * 0.62,
);
</script>

<template>
  <div ref="wrapper" class="relative w-full" @mousemove.capture="onMove" @mouseleave="onLeave">
    <!-- capture 阶段监听：unovis 会在自己的 mousemove 里 preventDefault/stopPropagation，
         冒泡阶段收不到事件，悬停提示就不会出现。 -->
    <ChartContainer :config="chartConfig" class="aspect-auto h-40 w-full">
      <VisXYContainer :data="series" :margin="{ left: 8, right: 12, top: 8, bottom: 4 }">
        <VisStackedBar :x="x" :y="yAccessors" :color="colors" :rounded="2" :bar-padding="0.3" />
        <VisAxis type="x" :tick-format="labelFor" :grid-line="false" />
        <VisAxis type="y" :tick-format="(value: number) => String(value)" :num-ticks="3" />
      </VisXYContainer>
    </ChartContainer>

    <span
      v-if="activeIndex !== null"
      class="bg-muted-foreground/40 pointer-events-none absolute top-2 bottom-6 w-px"
      :style="{ left: `${anchor}px` }"
      data-active-guide
    />

    <div
      v-if="activePoint"
      class="pointer-events-none absolute top-2 z-10"
      :style="
        flip
          ? { left: `${anchor - 12}px`, transform: 'translateX(-100%)' }
          : { left: `${anchor + 12}px` }
      "
      data-active-tooltip-anchor
    >
      <ActiveUserTooltip :payload="activePoint" :rows="legendRows" :label="activeLabel" />
    </div>
  </div>
</template>
