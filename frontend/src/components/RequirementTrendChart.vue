<script setup lang="ts">
import { VisAxis, VisLine, VisXYContainer } from '@unovis/vue';
import { computed } from 'vue';

import type { RequirementDailyPoint } from '@/api/types';
import {
  ChartContainer,
  ChartCrosshair,
  ChartTooltipContent,
  componentToString,
  type ChartConfig,
} from '@/components/ui/chart';
import { formatDayLabel } from '@/utils/stats';

const props = defineProps<{
  points: RequirementDailyPoint[];
}>();

const chartConfig: ChartConfig = {
  created: { label: '新建', color: 'var(--chart-3)' },
  completed: { label: '完成', color: 'var(--chart-5)' },
};

const x = (_point: RequirementDailyPoint, index: number) => index;
const created = (point: RequirementDailyPoint) => point.created;
const completed = (point: RequirementDailyPoint) => point.completed;

const labelFor = (value: number | Date) => formatDayLabel(props.points[Number(value)]?.date ?? '');
const tooltip = computed(() =>
  componentToString(chartConfig, ChartTooltipContent, { labelFormatter: labelFor }),
);
</script>

<template>
  <ChartContainer :config="chartConfig" class="aspect-auto h-40 w-full">
    <VisXYContainer :data="points" :margin="{ left: 8, right: 12, top: 8, bottom: 4 }">
      <VisLine
        :x="x"
        :y="[created, completed]"
        :color="['var(--chart-3)', 'var(--chart-5)']"
        :line-width="2"
      />
      <VisAxis type="x" :tick-format="labelFor" :grid-line="false" />
      <VisAxis type="y" :tick-format="(value: number) => String(value)" :num-ticks="3" />
      <ChartCrosshair :template="tooltip" color="var(--muted-foreground)" />
    </VisXYContainer>
  </ChartContainer>
</template>
