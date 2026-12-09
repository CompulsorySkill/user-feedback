<script setup lang="ts">
import { VisDonut, VisSingleContainer } from '@unovis/vue';
import { computed, ref } from 'vue';

import type { CategorySlice } from '@/api/types';
import { ChartContainer, type ChartConfig } from '@/components/ui/chart';
import { categoryLabel } from '@/utils/category';
import { formatCount } from '@/utils/stats';

const props = defineProps<{
  slices: CategorySlice[];
}>();

// 后端恒定返回 7 档（含未分类，缺的填 0），顺序也是后端定的，这里只做展示映射。
const TONES = [
  'var(--chart-1)',
  'var(--chart-2)',
  'var(--chart-3)',
  'var(--chart-4)',
  'var(--chart-5)',
];

function keyOf(slice: CategorySlice): string {
  return slice.category ?? 'unclassified';
}

const rows = computed(() =>
  props.slices.map((slice, index) => ({
    ...slice,
    key: keyOf(slice),
    label: categoryLabel(slice.category),
    // 7 档只有 5 个图表色：按固定顺序循环分配，同一天同一档颜色永远一致。
    color: TONES[index % TONES.length],
  })),
);

const total = computed(() => rows.value.reduce((sum, row) => sum + row.count, 0));

const value = (slice: CategorySlice) => slice.count;
// 颜色直接取行上的 color：`rows` 是 `slices` 的展开副本，按 `indexOf` 回查必然是 -1，
// 全部落到回退色就会读成「饼图只有一个颜色」。
const colorFor = (slice: CategorySlice & { color: string }) => slice.color;

const chartConfig = computed<ChartConfig>(() =>
  Object.fromEntries(rows.value.map((row) => [row.key, { label: row.label, color: row.color }])),
);

function share(count: number): string {
  if (total.value === 0) return '0%';
  const percent = Math.round((count / total.value) * 100);
  return `${percent}%`;
}

/**
 * 环图的悬停提示只能自己做：unovis 的 donut 没有内置 tooltip，
 * 而 `VisCrosshair` 在函数模板下也不出内容（见 ActiveUserChart 的注释）。
 * 用与环图一致的顺序（从 12 点顺时针）把光标角度换算回分档。
 */
const donut = ref<HTMLElement | null>(null);
const activeIndex = ref<number | null>(null);
const anchorX = ref(0);
const anchorY = ref(0);

/** 只有 count > 0 的档才画弧，能悬停的也只有它们。 */
const hoverable = computed(() => rows.value.filter((row) => row.count > 0));

function onMove(event: MouseEvent): void {
  const box = donut.value?.getBoundingClientRect();
  if (!box || hoverable.value.length === 0) return;

  const cx = box.width / 2;
  const cy = box.height / 2;
  const dx = event.clientX - box.left - cx;
  const dy = event.clientY - box.top - cy;
  // 内圈（空洞）不响应：那里没有分档可指。
  if (Math.hypot(dx, dy) < box.width * 0.22) {
    activeIndex.value = null;
    return;
  }

  // atan2 以 3 点方向为 0；环图从 12 点开始顺时针，所以换一下基。
  const angle = (Math.atan2(dx, -dy) + Math.PI * 2) % (Math.PI * 2);
  const ringTotal = hoverable.value.reduce((sum, row) => sum + row.count, 0);
  let acc = 0;
  let found = hoverable.value.length - 1;
  for (const [index, row] of hoverable.value.entries()) {
    acc += row.count / ringTotal;
    if (angle / (Math.PI * 2) <= acc) {
      found = index;
      break;
    }
  }
  activeIndex.value = found;
  anchorX.value = Math.min(Math.max(event.clientX - box.left, 0), box.width);
  anchorY.value = Math.min(Math.max(event.clientY - box.top, 0), box.height);
}

function onLeave(): void {
  activeIndex.value = null;
}

const activeRow = computed(() =>
  activeIndex.value === null ? null : (hoverable.value[activeIndex.value] ?? null),
);
</script>

<template>
  <div class="flex items-center gap-5">
    <div
      ref="donut"
      class="relative h-40 w-40 shrink-0"
      @mousemove.capture="onMove"
      @mouseleave="onLeave"
    >
      <ChartContainer :config="chartConfig" class="aspect-square h-40 w-40 justify-center">
        <VisSingleContainer :data="rows" :margin="{ top: 4, bottom: 4, left: 4, right: 4 }">
          <VisDonut :value="value" :color="colorFor" :arc-width="22" :pad-angle="0.02" />
        </VisSingleContainer>
      </ChartContainer>

      <div
        v-if="activeRow"
        class="border-border/50 bg-background pointer-events-none absolute z-10 grid min-w-28 gap-1 rounded-lg border px-2.5 py-1.5 text-xs/relaxed shadow-xl"
        :style="{
          left: `${anchorX}px`,
          top: `${anchorY}px`,
          transform: anchorX > 96 ? 'translate(-100%, -50%)' : 'translate(12px, -50%)',
        }"
        data-category-tooltip
      >
        <div class="flex items-center gap-2">
          <span
            class="size-2.5 shrink-0 rounded-full"
            :style="{ background: activeRow.color }"
            aria-hidden="true"
          />
          <span class="font-medium">{{ activeRow.label }}</span>
        </div>
        <div class="text-muted-foreground flex items-center justify-between gap-3">
          <span class="font-mono tabular-nums">{{ formatCount(activeRow.count) }}</span>
          <span class="font-mono tabular-nums">{{ share(activeRow.count) }}</span>
        </div>
      </div>
    </div>

    <ul class="flex min-w-0 flex-1 flex-col gap-1.5" data-category-legend>
      <li
        v-for="row in rows"
        :key="row.key"
        class="flex items-center gap-2 text-xs"
        data-category-row
      >
        <span
          class="size-2.5 shrink-0 rounded-full"
          :style="{ background: row.color }"
          aria-hidden="true"
        />
        <span class="text-muted-foreground flex-1 truncate">{{ row.label }}</span>
        <span class="font-mono tabular-nums">{{ formatCount(row.count) }}</span>
        <span class="text-muted-foreground w-9 text-right font-mono tabular-nums">
          {{ share(row.count) }}
        </span>
      </li>
    </ul>
  </div>
</template>
