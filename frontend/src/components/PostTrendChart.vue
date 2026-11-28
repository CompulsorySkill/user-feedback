<script setup lang="ts">
import { VisArea, VisAxis, VisXYContainer } from '@unovis/vue';
import { computed } from 'vue';

import type { PostTrendPoint } from '@/api/types';
import {
  ChartContainer,
  ChartCrosshair,
  ChartTooltipContent,
  componentToString,
  type ChartConfig,
} from '@/components/ui/chart';
import { formatDayLabel } from '@/utils/stats';

const props = defineProps<{
  points: PostTrendPoint[];
}>();

const chartConfig: ChartConfig = {
  count: { label: '新增反馈', color: 'var(--chart-1)' },
};

// 后端已按自然日零填充，这里只负责把 `date` 还原成刻度文案。
const series = computed(() => props.points);

const x = (_point: PostTrendPoint, index: number) => index;
const y = (point: PostTrendPoint) => point.count;

// 十字光标的 x 是索引（unovis 传 number | Date），刻度文案统一走这里。
const labelFor = (value: number | Date) => formatDayLabel(series.value[Number(value)]?.date ?? '');
const tooltip = computed(() =>
  componentToString(chartConfig, ChartTooltipContent, { labelFormatter: labelFor }),
);
</script>

<template>
  <ChartContainer :config="chartConfig" class="aspect-auto h-64 w-full">
    <VisXYContainer :data="series" :margin="{ left: 8, right: 16, top: 12, bottom: 4 }">
      <VisArea :x="x" :y="y" color="var(--chart-1)" :opacity="0.18" :line="true" :line-width="2" />
      <VisAxis type="x" :tick-format="labelFor" :grid-line="false" />
      <VisAxis type="y" :tick-format="(value: number) => String(value)" :num-ticks="4" />
      <ChartCrosshair :template="tooltip" color="var(--chart-1)" />
    </VisXYContainer>
  </ChartContainer>
</template>
