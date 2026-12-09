<script setup lang="ts">
import { computed } from 'vue';

import type { RequirementStats } from '@/api/types';
import { formatCount } from '@/utils/stats';

const props = defineProps<{
  requirements: RequirementStats;
  /** 看板视角下需求项仍是全站口径，用一个小标记说清楚。 */
  siteScope?: boolean;
}>();

const items = computed(() => [
  { key: 'total', label: '需求项总数', value: formatCount(props.requirements.total) },
  { key: 'open', label: '未完成', value: formatCount(props.requirements.open) },
  { key: 'done', label: '已完成', value: formatCount(props.requirements.done) },
  { key: 'unassigned', label: '无人负责', value: formatCount(props.requirements.unassigned) },
  {
    key: 'avg',
    label: '平均完成时长',
    value: props.requirements.avg_days === null ? '—' : `${props.requirements.avg_days} 天`,
  },
]);

const percent = computed(() => Math.round(props.requirements.completion_rate * 100));
</script>

<template>
  <section
    class="border-border bg-card flex flex-col gap-4 rounded-lg border px-4 py-4"
    aria-label="需求项概览"
    data-requirement-overview
  >
    <div class="flex items-baseline justify-between">
      <h2 class="text-base font-medium">需求项概览</h2>
      <span class="text-muted-foreground text-xs">
        {{ requirements.total === 0 ? '还没有需求项' : `完成率 ${percent}%` }}
        <span v-if="siteScope" data-site-scope>· 全站</span>
      </span>
    </div>

    <div class="grid grid-cols-5 gap-3">
      <div v-for="item in items" :key="item.key" class="flex flex-col gap-1" data-requirement-stat>
        <span class="text-muted-foreground text-xs">{{ item.label }}</span>
        <span class="font-mono text-lg font-semibold tabular-nums">{{ item.value }}</span>
      </div>
    </div>

    <div
      v-if="requirements.total > 0"
      class="bg-muted h-2 w-full overflow-hidden rounded-full"
      data-requirement-progress
      role="progressbar"
      :aria-valuenow="percent"
      aria-valuemin="0"
      aria-valuemax="100"
      aria-label="需求项完成率"
    >
      <span
        class="block h-full rounded-full transition-[width]"
        :style="{ width: `${percent}%`, background: 'var(--primary)' }"
      />
    </div>
  </section>
</template>
