<script setup lang="ts">
import { computed } from 'vue';

const props = defineProps<{
  /** 当前数据点（已摊平：`{date, u1, anonymous, other}`）。 */
  payload?: Record<string, number | string>;
  /** 图例行，与柱子同色同序。 */
  rows?: { key: string; name: string; color: string }[];
  /** 已算好的日期标题。 */
  label?: string;
}>();

/** 只列当天真正有人的项：一屏 7 行 0 只会把信息埋掉。 */
const visibleRows = computed(() =>
  (props.rows ?? []).filter((row) => Number(props.payload?.[row.key] ?? 0) > 0),
);

function valueOf(key: string): number {
  return Number(props.payload?.[key] ?? 0);
}
</script>

<template>
  <div
    class="border-border/50 bg-background grid min-w-32 gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs/relaxed shadow-xl"
    data-active-tooltip
  >
    <div class="font-medium">{{ label ?? payload?.date }}</div>
    <!-- 全部为 0 时只留日期：这一天没人活跃，列一排 0 没有信息量。 -->
    <div v-for="row in visibleRows" :key="row.key" class="flex items-center gap-2" data-tooltip-row>
      <span
        class="size-2.5 shrink-0 rounded-full"
        :style="{ background: row.color }"
        aria-hidden="true"
      />
      <span class="text-muted-foreground flex-1 truncate">{{ row.name }}</span>
      <span class="font-mono tabular-nums">{{ valueOf(row.key) }}</span>
    </div>
  </div>
</template>
