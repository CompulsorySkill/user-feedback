<script setup lang="ts">
import { IconLoader2, IconRefresh } from '@tabler/icons-vue';
import { computed, onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';

import { ApiError } from '@/api/client';
import { getDashboard } from '@/api/dashboard';
import type { DashboardSummary } from '@/api/types';
import EmptyState from '@/components/EmptyState.vue';
import PostCard from '@/components/PostCard.vue';
import { Button } from '@/components/ui/button';
import { useReloadOnIdentityChange } from '@/composables/useReloadOnIdentityChange';
import { formatRelative } from '@/utils/date';

const dashboard = ref<DashboardSummary | null>(null);
const loading = ref(true);
const errorMessage = ref('');

/** 统计条只展示四项，没有投票总数。 */
const stats = computed(() => {
  const counts = dashboard.value?.counts;
  return [
    { key: 'posts', label: '反馈总数', value: counts?.posts ?? 0 },
    { key: 'unclosed', label: '未关闭', value: counts?.unclosed ?? 0 },
    { key: 'recent', label: '近 7 天新增', value: counts?.recent ?? 0 },
    { key: 'boards', label: '看板数', value: counts?.boards ?? 0 },
  ];
});

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  try {
    dashboard.value = await getDashboard();
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError ? error.message : '无法加载首页数据，请稍后重试。';
  } finally {
    loading.value = false;
  }
}

onMounted(load);
// 首页内容按看板可见性过滤，换身份必须重拉。
useReloadOnIdentityChange(() => void load());
</script>

<template>
  <div class="container">
    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载首页…
    </p>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" variant="ghost" size="lg" @click="load">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <div v-else-if="dashboard" class="flex flex-col gap-8">
      <header class="flex flex-col gap-1">
        <h1 class="text-2xl font-semibold tracking-tight">首页</h1>
      </header>

      <section class="grid grid-cols-4 gap-3" aria-label="站点统计">
        <div
          v-for="stat in stats"
          :key="stat.key"
          data-stat
          class="flex flex-col gap-1 rounded-lg border border-border bg-card px-4 py-3"
        >
          <span data-stat-label class="text-xs text-muted-foreground">{{ stat.label }}</span>
          <span data-stat-value class="text-2xl font-semibold tabular-nums">{{ stat.value }}</span>
        </div>
      </section>

      <div class="grid grid-cols-2 gap-8">
        <section class="flex flex-col gap-3" aria-label="站内公告">
          <div class="flex items-baseline justify-between">
            <h2 class="text-base font-medium">站内公告</h2>
            <RouterLink
              to="/announcements"
              class="text-xs text-muted-foreground hover:text-foreground"
            >
              查看全部 →
            </RouterLink>
          </div>

          <EmptyState v-if="!dashboard.announcements.length" title="还没有公告" />

          <ul v-else class="flex flex-col gap-2">
            <li
              v-for="item in dashboard.announcements"
              :key="item.id"
              data-announcement
              class="flex flex-col gap-1 rounded-lg border border-border bg-card px-3 py-2"
            >
              <div class="flex items-baseline gap-2">
                <span
                  v-if="item.is_pinned"
                  data-pinned-flag
                  class="rounded bg-accent px-1.5 py-0.5 text-[10px] text-accent-foreground"
                >
                  置顶
                </span>
                <RouterLink
                  :to="`/announcements/${item.id}`"
                  data-entry-title
                  class="text-sm font-medium hover:underline"
                >
                  {{ item.title }}
                </RouterLink>
                <span class="ml-auto text-[11px] text-muted-foreground">
                  {{ formatRelative(item.published_at ?? item.created_at) }}
                </span>
              </div>
              <p v-if="item.excerpt" class="text-xs text-muted-foreground">
                {{ item.excerpt }}
              </p>
            </li>
          </ul>
        </section>

        <section class="flex flex-col gap-3" aria-label="更新日志">
          <div class="flex items-baseline justify-between">
            <h2 class="text-base font-medium">更新日志</h2>
            <RouterLink to="/changelog" class="text-xs text-muted-foreground hover:text-foreground">
              查看全部 →
            </RouterLink>
          </div>

          <EmptyState v-if="!dashboard.changelogs.length" title="还没有更新日志" />

          <ul v-else class="flex flex-col gap-2">
            <li
              v-for="item in dashboard.changelogs"
              :key="item.id"
              data-changelog
              class="flex items-baseline gap-2 rounded-lg border border-border bg-card px-3 py-2"
            >
              <RouterLink
                :to="`/changelog/${item.id}`"
                data-entry-title
                class="text-sm font-medium hover:underline"
              >
                {{ item.title }}
              </RouterLink>
              <span class="ml-auto text-[11px] text-muted-foreground">
                {{ formatRelative(item.published_at ?? item.created_at) }}
              </span>
            </li>
          </ul>
        </section>
      </div>

      <section class="flex flex-col gap-3" aria-label="最近反馈">
        <h2 class="text-base font-medium">最近反馈</h2>

        <EmptyState
          v-if="!dashboard.recent_posts.length"
          title="还没有反馈"
          description="有新的反馈时，这里会显示最近 8 条。"
        />

        <div v-else class="flex flex-col gap-3">
          <PostCard
            v-for="post in dashboard.recent_posts"
            :key="post.id"
            :post="post"
            show-board
            compact
          />
        </div>
      </section>
    </div>
  </div>
</template>
