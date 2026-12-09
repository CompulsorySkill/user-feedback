<script setup lang="ts">
import { IconLoader2, IconRefresh } from '@tabler/icons-vue';
import { onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';

import { ApiError } from '@/api/client';
import { getRoadmap } from '@/api/roadmap';
import type { RoadmapResponse } from '@/api/types';
import { Button } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { REQUIREMENT_PRIORITY_LABELS } from '@/utils/category';

const roadmap = ref<RoadmapResponse | null>(null);
const loading = ref(true);
const loadingMore = ref(false);
const errorMessage = ref('');
const moreError = ref('');

const COLUMNS: Array<{ key: 'planned' | 'started'; label: string }> = [
  { key: 'planned', label: '已计划' },
  { key: 'started', label: '进行中' },
];

function messageFor(error: unknown): string {
  return error instanceof ApiError ? error.message : '无法加载路线图，请稍后重试。';
}

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  try {
    roadmap.value = await getRoadmap();
  } catch (error) {
    errorMessage.value = messageFor(error);
  } finally {
    loading.value = false;
  }
}

async function loadMoreCompleted(): Promise<void> {
  if (!roadmap.value?.completed_next_cursor || loadingMore.value) return;
  loadingMore.value = true;
  moreError.value = '';
  try {
    const page = await getRoadmap(roadmap.value.completed_next_cursor);
    const seen = new Set(roadmap.value.completed.map((item) => item.id));
    roadmap.value = {
      ...roadmap.value,
      completed: [...roadmap.value.completed, ...page.completed.filter((i) => !seen.has(i.id))],
      completed_next_cursor: page.completed_next_cursor,
    };
  } catch (error) {
    moreError.value = messageFor(error);
  } finally {
    loadingMore.value = false;
  }
}

onMounted(load);
</script>

<template>
  <div class="container">
    <header class="page-header">
      <h1>路线图</h1>
      <p class="text-muted-foreground mt-1 text-sm">我们正在做和准备做的事。</p>
    </header>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载路线图…
    </p>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" variant="outline" size="lg" @click="load">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <template v-else-if="roadmap">
      <Empty v-if="!roadmap.planned.length && !roadmap.started.length && !roadmap.completed.length">
        <EmptyHeader>
          <EmptyTitle>路线图还在整理，稍后再来看看。</EmptyTitle>
        </EmptyHeader>
      </Empty>

      <template v-else>
        <div class="grid grid-cols-2 gap-6" data-roadmap-board>
          <section
            v-for="column in COLUMNS"
            :key="column.key"
            class="flex min-w-0 flex-col gap-3"
            :aria-label="column.label"
          >
            <h2 class="text-sm font-semibold text-foreground">{{ column.label }}</h2>
            <div class="flex flex-col gap-2">
              <RouterLink
                v-for="item in roadmap[column.key]"
                :key="item.id"
                :to="`/roadmap/${item.id}`"
                class="rounded-lg border border-border bg-card px-3.5 py-3 transition-colors hover:border-input"
                data-roadmap-card
              >
                <span class="block text-sm font-medium text-foreground">{{ item.title }}</span>
                <span class="text-muted-foreground mt-1 block text-xs">
                  优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}
                </span>
              </RouterLink>
              <p v-if="!roadmap[column.key].length" class="text-muted-foreground text-xs">
                这一栏暂时是空的。
              </p>
            </div>
          </section>
        </div>

        <section
          v-if="roadmap.completed.length"
          class="mt-8 flex flex-col gap-3"
          aria-label="已上线"
        >
          <h2 class="text-sm font-semibold text-foreground">已上线</h2>
          <ul class="flex flex-col gap-1.5">
            <li v-for="item in roadmap.completed" :key="item.id">
              <RouterLink
                :to="`/roadmap/${item.id}`"
                class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-1.5 text-sm hover:bg-accent"
                data-roadmap-completed
              >
                <span class="font-medium text-foreground">{{ item.title }}</span>
                <span class="text-muted-foreground text-xs">
                  优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}
                </span>
              </RouterLink>
            </li>
          </ul>
          <p v-if="moreError" class="inline-error">
            <span>{{ moreError }}</span>
          </p>
          <Button
            v-if="roadmap.completed_next_cursor"
            type="button"
            variant="ghost"
            size="lg"
            :disabled="loadingMore"
            @click="loadMoreCompleted"
          >
            <IconLoader2 v-if="loadingMore" class="spin" :size="15" :stroke-width="2" />
            {{ loadingMore ? '加载中…' : '加载更多' }}
          </Button>
        </section>
      </template>
    </template>
  </div>
</template>
