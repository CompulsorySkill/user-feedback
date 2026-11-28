<script setup lang="ts">
import {
  IconChartAreaLine,
  IconChartBar,
  IconChartLine,
  IconChartPie,
  IconLoader2,
  IconRefresh,
  IconUsers,
  IconUsersGroup,
} from '@tabler/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { ApiError } from '@/api/client';
import { getStats } from '@/api/stats';
import type { StatsSummary, StatsWindow } from '@/api/types';
import ActiveUserChart from '@/components/ActiveUserChart.vue';
import AssigneeChart from '@/components/AssigneeChart.vue';
import BoardBreakdownChart from '@/components/BoardBreakdownChart.vue';
import PostTrendChart from '@/components/PostTrendChart.vue';
import StatusBreakdownChart from '@/components/StatusBreakdownChart.vue';
import TaskOverview from '@/components/TaskOverview.vue';
import TaskTrendChart from '@/components/TaskTrendChart.vue';
import { Button } from '@/components/ui/button';
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from '@/components/ui/empty';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useReloadOnIdentityChange } from '@/composables/useReloadOnIdentityChange';
import { formatCount } from '@/utils/stats';

const WINDOWS: StatsWindow[] = [7, 30, 90];
const DEFAULT_WINDOW: StatsWindow = 30;

const route = useRoute();
const router = useRouter();

/** 非法值一律回落 30；URL 由 `watch` 修正，避免「看的和地址栏的不一样」。 */
function normalizeWindow(raw: unknown): StatsWindow {
  const parsed = Number(Array.isArray(raw) ? raw[0] : raw);
  return WINDOWS.find((window) => window === parsed) ?? DEFAULT_WINDOW;
}

const days = computed<StatsWindow>(() => normalizeWindow(route.query.days));

/** 状态分布的下钻看板：`null` = 全部看板。 */
const boardFilter = computed<string | null>(() => {
  const raw = route.query.board;
  const value = Array.isArray(raw) ? raw[0] : raw;
  return value ? String(value) : null;
});

const stats = ref<StatsSummary | null>(null);
const loading = ref(true);
/** 换窗口时的重拉：保留上一次的数据，不闪骨架。 */
const refreshing = ref(false);
const errorMessage = ref('');
const refreshError = ref('');
/** 请求序号：连点窗口 / 看板时只认最后一次，避免旧响应盖回去。 */
let requestSeq = 0;

const cards = computed(() => {
  const counts = stats.value?.counts;
  return [
    { key: 'posts', label: '反馈总数', value: counts?.posts ?? 0 },
    { key: 'unclosed', label: '未关闭', value: counts?.unclosed ?? 0 },
    { key: 'recent', label: '近 7 天新增', value: counts?.recent ?? 0 },
    { key: 'closed', label: '已关闭', value: counts?.closed ?? 0 },
  ];
});

const series = computed(() => stats.value?.series ?? []);
const windowTotal = computed(() => series.value.reduce((total, point) => total + point.count, 0));
const activeSeries = computed(() => stats.value?.active_user_series ?? []);
const activeUsers = computed(() => stats.value?.counts.active_users ?? 0);
const activeAnonymous = computed(() => stats.value?.counts.active_anonymous ?? 0);
const topUsers = computed(() => stats.value?.top_users ?? []);
const hasActiveData = computed(() =>
  activeSeries.value.some((point) => Object.values(point.counts).some((count) => count > 0)),
);

/** 图例 = 图例兼榜单：Top 5 各一色，匿名用灰，其他用边框色（为 0 时不出现）。 */
const activeLegend = computed(() => {
  const colors = [
    'var(--chart-1)',
    'var(--chart-2)',
    'var(--chart-3)',
    'var(--chart-4)',
    'var(--chart-5)',
  ];
  const total = (key: string) =>
    activeSeries.value.reduce((sum, point) => sum + (point.counts[key] ?? 0), 0);

  const rows = topUsers.value.map((user, index) => ({
    key: `u${user.user_id}`,
    name: user.name,
    color: colors[index % colors.length],
    total: total(`u${user.user_id}`),
  }));
  rows.push({
    key: 'anonymous',
    name: '匿名',
    color: 'var(--muted-foreground)',
    total: total('anonymous'),
  });
  const other = total('other');
  if (other > 0) {
    rows.push({ key: 'other', name: '其他', color: 'var(--border)', total: other });
  }
  return rows;
});
const taskSeries = computed(() => stats.value?.task_series ?? []);
const taskAssignees = computed(() => stats.value?.task_assignees ?? []);
const taskAccepted = computed(() =>
  taskSeries.value.reduce((sum, point) => sum + point.accepted, 0),
);
const taskCompleted = computed(() =>
  taskSeries.value.reduce((sum, point) => sum + point.completed, 0),
);
const hasTaskFlow = computed(() =>
  taskSeries.value.some((point) => point.accepted > 0 || point.completed > 0),
);
const statusSlices = computed(() => stats.value?.status_breakdown ?? []);
const boardSlices = computed(() => stats.value?.board_breakdown ?? []);
const boardOptions = computed(() =>
  boardSlices.value.map((slice) => ({ value: slice.slug, label: slice.name })),
);
const appliedBoard = computed(() => stats.value?.board ?? null);
const hasStatusData = computed(() => statusSlices.value.some((slice) => slice.count > 0));
const hasBoardData = computed(() => boardSlices.value.some((slice) => slice.count > 0));

function messageFor(error: unknown): string {
  if (error instanceof ApiError) {
    return error.status === 403 ? '需要管理员权限。' : error.message;
  }
  return '无法加载统计数据，请稍后重试。';
}

async function load(): Promise<void> {
  const requestingDays = days.value;
  const requestingBoard = boardFilter.value;
  const seq = ++requestSeq;
  if (stats.value) refreshing.value = true;
  else loading.value = true;
  errorMessage.value = '';
  refreshError.value = '';
  try {
    const result = await getStats({ days: requestingDays, board: requestingBoard });
    if (seq !== requestSeq) return;
    stats.value = result;
    // 后端把未知 slug 当「未筛选」，这里把失效的看板从 URL 上摘掉，地址栏与页面才一致。
    if (requestingBoard && result.board === null) {
      const { board: _dropped, ...rest } = route.query;
      void router.replace({ query: rest });
    }
  } catch (error) {
    // 已有数据就只提示，不整页清空（切窗口 / 切看板失败不该丢掉上一屏）。
    if (stats.value) refreshError.value = messageFor(error);
    else errorMessage.value = messageFor(error);
  } finally {
    loading.value = false;
    refreshing.value = false;
  }
}

/** 窗口写进 URL：可分享、刷新保持；非法值由 normalizeWindow 兜住。 */
function selectWindow(value: unknown): void {
  const next = normalizeWindow(value);
  void router.replace({ query: { ...route.query, days: String(next) } });
}

/** 看板筛选只作用于状态分布；「全部看板」用 `'all'` 哨兵，写 URL 时直接移除该键。 */
function selectBoard(value: unknown): void {
  const next = value === 'all' || value === '' ? null : String(value);
  const { board: _current, ...rest } = route.query;
  void router.replace({ query: next ? { ...rest, board: next } : rest });
}

onMounted(() => {
  // 缺省或非法值都改写成合法值，否则地址栏与页面上的窗口会对不上。
  if (String(route.query.days) !== String(days.value)) {
    void router.replace({ query: { ...route.query, days: String(days.value) } });
  }
  void load();
});
watch(days, () => void load());
watch(boardFilter, () => void load());
// 统计是管理员全量口径，但退出登录后仍该重新取（此时接口 403，页面会提示）。
useReloadOnIdentityChange(() => void load());
</script>

<template>
  <div class="container">
    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载统计数据…
    </p>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" variant="ghost" size="lg" @click="load">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <div v-else-if="stats" class="flex flex-col gap-8">
      <header class="flex items-start justify-between gap-4">
        <div class="flex flex-col gap-1">
          <h1 class="text-2xl font-semibold tracking-tight">数据统计</h1>
          <p class="text-muted-foreground text-xs">
            {{
              appliedBoard
                ? `指标卡、趋势与状态分布按「${appliedBoard.name}」统计；活跃用户、任务与看板分布仍为全站。`
                : '全站口径，包含不可查看看板下的反馈。'
            }}
          </p>
        </div>

        <div class="flex items-center gap-4 text-xs">
          <label class="flex items-center gap-2" data-window-picker>
            <span class="text-muted-foreground">时间窗</span>
            <Select :model-value="String(days)" @update:model-value="selectWindow">
              <SelectTrigger size="sm" class="w-28" aria-label="统计时间窗">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem
                  v-for="option in WINDOWS"
                  :key="option"
                  :value="String(option)"
                  size="sm"
                >
                  近 {{ option }} 天
                </SelectItem>
              </SelectContent>
            </Select>
          </label>

          <label class="flex items-center gap-2" data-board-picker>
            <span class="text-muted-foreground">看板</span>
            <Select :model-value="appliedBoard?.slug ?? 'all'" @update:model-value="selectBoard">
              <SelectTrigger size="sm" class="w-36" aria-label="按看板切换反馈口径">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all" size="sm">全部看板</SelectItem>
                <SelectItem
                  v-for="option in boardOptions"
                  :key="option.value"
                  :value="option.value"
                  size="sm"
                >
                  {{ option.label }}
                </SelectItem>
              </SelectContent>
            </Select>
          </label>
        </div>
      </header>

      <p v-if="refreshError" class="inline-error" data-refresh-error>
        <span>{{ refreshError }}</span>
        <Button type="button" variant="ghost" size="lg" @click="load">
          <IconRefresh :size="15" :stroke-width="2" /> 重试
        </Button>
      </p>

      <section class="grid grid-cols-4 gap-3" aria-label="站点统计">
        <div
          v-for="card in cards"
          :key="card.key"
          data-stat
          class="border-border bg-card flex flex-col gap-1 rounded-lg border px-4 py-3"
        >
          <span data-stat-label class="text-muted-foreground text-xs">{{ card.label }}</span>
          <span data-stat-value class="font-mono text-2xl font-semibold tabular-nums">
            {{ formatCount(card.value) }}
          </span>
        </div>
      </section>

      <section
        class="border-border bg-card flex flex-col gap-3 rounded-lg border px-4 py-4"
        aria-label="新增反馈趋势"
      >
        <div class="flex items-baseline justify-between">
          <h2 class="text-base font-medium">近 {{ stats.days }} 天新增反馈</h2>
          <span class="text-muted-foreground text-xs">
            共 {{ formatCount(windowTotal) }} 条{{ appliedBoard ? `（${appliedBoard.name}）` : '' }}
          </span>
        </div>

        <PostTrendChart v-if="windowTotal > 0" :points="series" />
        <Empty v-else data-empty-trend>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <IconChartAreaLine :size="20" :stroke-width="1.6" />
            </EmptyMedia>
            <EmptyTitle>这段时间还没有新增反馈</EmptyTitle>
            <EmptyDescription>换一个时间窗，或等第一条反馈进来。</EmptyDescription>
          </EmptyHeader>
        </Empty>
      </section>

      <div class="grid grid-cols-2 gap-6">
        <section
          class="border-border bg-card flex flex-col gap-3 rounded-lg border px-4 py-4 min-w-0"
          aria-label="活跃用户"
        >
          <div class="flex items-baseline justify-between gap-2" data-active-summary>
            <h2 class="text-base font-medium">活跃用户</h2>
            <span class="text-muted-foreground text-xs">
              登录 {{ formatCount(activeUsers) }} 人 · 匿名 {{ formatCount(activeAnonymous) }}
              <span v-if="appliedBoard" data-site-scope>· 全站</span>
            </span>
          </div>

          <div v-if="hasActiveData" class="flex items-stretch gap-4">
            <div class="flex min-w-0 flex-1 flex-col justify-center">
              <ActiveUserChart :points="activeSeries" :top-users="topUsers" />
            </div>
            <ul class="flex w-40 shrink-0 flex-col justify-center gap-1.5" data-top-users>
              <li
                v-for="item in activeLegend"
                :key="item.key"
                class="flex items-center gap-2 text-xs"
                data-legend-item
              >
                <span
                  class="size-2.5 shrink-0 rounded-full"
                  :style="{ background: item.color }"
                  aria-hidden="true"
                />
                <span class="min-w-0 flex-1 truncate" :title="item.name">{{ item.name }}</span>
                <span class="font-mono tabular-nums">{{ formatCount(item.total) }}</span>
              </li>
            </ul>
          </div>
          <Empty v-else data-empty-active>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <IconUsers :size="20" :stroke-width="1.6" />
              </EmptyMedia>
              <EmptyTitle>这段时间没有登录用户参与</EmptyTitle>
              <EmptyDescription>发帖、评论或投票都算活跃。</EmptyDescription>
            </EmptyHeader>
          </Empty>
        </section>

        <section
          class="border-border bg-card flex flex-col gap-3 rounded-lg border px-4 py-4 min-w-0"
          aria-label="状态分布"
        >
          <div class="flex items-baseline justify-between gap-2">
            <div class="flex items-baseline gap-2">
              <h2 class="text-base font-medium">状态分布</h2>
              <span
                v-if="appliedBoard"
                class="text-muted-foreground text-xs"
                data-board-filter-hint
              >
                ·「{{ appliedBoard.name }}」
              </span>
            </div>
          </div>
          <StatusBreakdownChart v-if="hasStatusData" :slices="statusSlices" />
          <Empty v-else data-empty-status>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <IconChartPie :size="20" :stroke-width="1.6" />
              </EmptyMedia>
              <EmptyTitle>还没有反馈</EmptyTitle>
              <EmptyDescription>有反馈之后这里会按状态分档。</EmptyDescription>
            </EmptyHeader>
          </Empty>
        </section>
      </div>

      <section
        class="border-border bg-card flex flex-col gap-3 rounded-lg border px-4 py-4 min-w-0"
        aria-label="看板分布"
      >
        <div class="flex items-baseline justify-between gap-2">
          <h2 class="text-base font-medium">看板分布</h2>
          <span v-if="appliedBoard" class="text-muted-foreground text-xs" data-site-scope>
            全站
          </span>
        </div>
        <BoardBreakdownChart v-if="hasBoardData" :slices="boardSlices" />
        <Empty v-else data-empty-board>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <IconChartBar :size="20" :stroke-width="1.6" />
            </EmptyMedia>
            <EmptyTitle>还没有看板数据</EmptyTitle>
            <EmptyDescription>某个看板收到第一条反馈后就会出现。</EmptyDescription>
          </EmptyHeader>
        </Empty>
      </section>

      <TaskOverview :tasks="stats.tasks" :site-scope="Boolean(appliedBoard)" />

      <div class="grid grid-cols-2 gap-6">
        <section
          class="border-border bg-card flex min-w-0 flex-col gap-3 rounded-lg border px-4 py-4"
          aria-label="任务流转趋势"
        >
          <div class="flex items-baseline justify-between gap-2">
            <h2 class="text-base font-medium">任务流转</h2>
            <span class="text-muted-foreground text-xs">
              近 {{ stats.days }} 天
              <span v-if="appliedBoard" data-site-scope>· 全站</span>
            </span>
          </div>

          <ul class="flex items-center gap-4 text-xs" data-task-flow-legend>
            <li class="flex items-center gap-1.5">
              <span
                class="size-2.5 rounded-full"
                :style="{ background: 'var(--chart-3)' }"
                aria-hidden="true"
              />
              接受
              <span class="font-mono tabular-nums">{{ formatCount(taskAccepted) }}</span>
            </li>
            <li class="flex items-center gap-1.5">
              <span
                class="size-2.5 rounded-full"
                :style="{ background: 'var(--chart-5)' }"
                aria-hidden="true"
              />
              完成
              <span class="font-mono tabular-nums">{{ formatCount(taskCompleted) }}</span>
            </li>
          </ul>
          <TaskTrendChart v-if="hasTaskFlow" :points="taskSeries" />
          <Empty v-else data-empty-task-flow>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <IconChartLine :size="20" :stroke-width="1.6" />
              </EmptyMedia>
              <EmptyTitle>这段时间没有任务流转</EmptyTitle>
              <EmptyDescription>被 @ 的人接受任务后就会出现。</EmptyDescription>
            </EmptyHeader>
          </Empty>
        </section>

        <section
          class="border-border bg-card flex min-w-0 flex-col gap-3 rounded-lg border px-4 py-4"
          aria-label="负责人分布"
        >
          <div class="flex items-baseline justify-between gap-2">
            <h2 class="text-base font-medium">负责人 Top 5</h2>
            <span class="text-muted-foreground text-xs">
              <span v-if="appliedBoard" data-site-scope>全站</span>
            </span>
          </div>

          <ul class="flex items-center gap-4 text-xs" data-assignee-legend>
            <li class="flex items-center gap-1.5">
              <span
                class="size-2.5 rounded-full"
                :style="{ background: 'var(--chart-5)' }"
                aria-hidden="true"
              />
              已完成
            </li>
            <li class="flex items-center gap-1.5">
              <span
                class="size-2.5 rounded-full"
                :style="{ background: 'var(--chart-3)' }"
                aria-hidden="true"
              />
              未完成
            </li>
          </ul>
          <AssigneeChart v-if="taskAssignees.length" :slices="taskAssignees" />
          <Empty v-else data-empty-assignees>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <IconUsersGroup :size="20" :stroke-width="1.6" />
              </EmptyMedia>
              <EmptyTitle>还没有人接受任务</EmptyTitle>
              <EmptyDescription>任务被接受后会按负责人汇总。</EmptyDescription>
            </EmptyHeader>
          </Empty>
        </section>
      </div>
    </div>
  </div>
</template>
