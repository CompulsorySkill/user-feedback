<script setup lang="ts">
import { computed } from 'vue';

import type { AssigneeSlice } from '@/api/types';
import { formatCount } from '@/utils/stats';

const props = defineProps<{
  slices: AssigneeSlice[];
}>();

// 接口已按任务总数降序，这里只做展示与堆叠比例。
const rows = computed(() =>
  props.slices.map((slice) => {
    const total = slice.open + slice.done;
    return {
      ...slice,
      total,
      doneShare: total === 0 ? 0 : (slice.done / total) * 100,
    };
  }),
);
</script>

<template>
  <ul class="flex flex-col gap-2" data-assignee-list>
    <li
      v-for="row in rows"
      :key="row.name"
      class="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-xs"
      data-assignee-row
    >
      <span class="text-muted-foreground truncate" :title="row.name">{{ row.name }}</span>
      <span class="bg-muted flex h-2 overflow-hidden rounded-full">
        <span
          class="block h-full"
          :style="{ width: `${row.doneShare}%`, background: 'var(--chart-5)' }"
          data-done-bar
        />
        <span class="block h-full flex-1" :style="{ background: 'var(--chart-3)' }" data-open-bar />
      </span>
      <span class="text-right font-mono tabular-nums">{{ formatCount(row.total) }}</span>
    </li>
  </ul>
</template>
