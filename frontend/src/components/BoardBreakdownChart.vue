<script setup lang="ts">
import { computed } from 'vue';

import type { BoardSlice } from '@/api/types';
import { formatCount } from '@/utils/stats';

const props = defineProps<{
  slices: BoardSlice[];
  limit?: number;
}>();

// 接口返回全部看板（含 0 反馈），图上只画前 N 个：0 条的空条只会把图撑长。
const visible = computed(() =>
  props.slices
    .filter((slice) => slice.count > 0)
    .sort((left, right) => right.count - left.count)
    .slice(0, props.limit ?? 10),
);

const peak = computed(() => visible.value.reduce((max, slice) => Math.max(max, slice.count), 0));

/** 极小值也给一点可见宽度，否则 1/200 会被画成 0 像素。 */
function width(count: number): string {
  if (peak.value === 0) return '0%';
  return `${Math.max((count / peak.value) * 100, 2)}%`;
}
</script>

<template>
  <ul class="flex flex-col gap-2" data-board-breakdown>
    <li
      v-for="slice in visible"
      :key="slice.slug"
      class="grid grid-cols-[14rem_1fr_4rem] items-center gap-3 text-xs"
      data-board-row
    >
      <span class="text-muted-foreground truncate" :title="slice.name">{{ slice.name }}</span>
      <span class="bg-muted h-2 overflow-hidden rounded-full">
        <span
          class="block h-full rounded-full"
          :style="{ width: width(slice.count), background: 'var(--chart-1)' }"
        />
      </span>
      <span class="text-right font-mono tabular-nums">{{ formatCount(slice.count) }}</span>
    </li>
  </ul>
</template>
