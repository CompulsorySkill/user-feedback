<script setup lang="ts">
import { IconLoader2, IconRefresh } from '@tabler/icons-vue';
import { computed, onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';

import { ApiError } from '@/api/client';
import { claimRequirement, unclaimRequirement } from '@/api/requirements';
import { getRoadmap } from '@/api/roadmap';
import type { RoadmapItem, RoadmapResponse } from '@/api/types';
import RequirementEditorDialog from '@/components/RequirementEditorDialog.vue';
import { Button } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { useAuthStore } from '@/stores/auth';
import { REQUIREMENT_PRIORITY_LABELS, ROADMAP_STATUS_LABELS } from '@/utils/category';
import { formatDateTime, formatRelative } from '@/utils/date';

const roadmap = ref<RoadmapResponse | null>(null);
const loading = ref(true);
const loadingMore = ref(false);
const errorMessage = ref('');
const moreError = ref('');

// 管理员不必绕到「站点管理」：在公开页就能认领、改状态、编辑。
const auth = useAuthStore();
const isAdmin = computed(() => auth.isAdmin);
const busyId = ref<string | null>(null);
const actionError = ref('');
const editorOpen = ref(false);
const editorId = ref<string | null>(null);

function openEditor(id?: string): void {
  editorId.value = id ?? null;
  editorOpen.value = true;
}

async function toggleClaim(item: RoadmapItem): Promise<void> {
  if (busyId.value) return;
  busyId.value = item.id;
  actionError.value = '';
  try {
    await (item.assigned_to_me ? unclaimRequirement(item.id) : claimRequirement(item.id));
    await load();
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '操作失败。';
  } finally {
    busyId.value = null;
  }
}

function messageFor(error: unknown): string {
  return error instanceof ApiError ? error.message : '无法加载路线图，请稍后重试。';
}

// 三个阶段的文案与空态保持一致，站内不让任何一栏显得「比别的栏特殊」。
const COLUMN_LABELS = ROADMAP_STATUS_LABELS;
type ColumnKey = keyof typeof COLUMN_LABELS;

const columns = computed<
  Array<{ key: ColumnKey; label: string; items: RoadmapResponse['planned'] }>
>(() => [
  { key: 'planned', label: COLUMN_LABELS.planned, items: roadmap.value?.planned ?? [] },
  { key: 'started', label: COLUMN_LABELS.started, items: roadmap.value?.started ?? [] },
  { key: 'completed', label: COLUMN_LABELS.completed, items: roadmap.value?.completed ?? [] },
]);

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
    <header class="page-header flex flex-wrap items-center justify-between gap-3">
      <h1>路线图</h1>
      <Button v-if="isAdmin" type="button" size="lg" @click="openEditor()">新建需求项</Button>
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

      <div v-else class="grid grid-cols-3 items-start gap-6" data-roadmap-board>
        <section
          v-for="column in columns"
          :key="column.key"
          class="flex min-w-0 flex-col gap-3"
          :data-column="column.key"
          :aria-label="column.label"
        >
          <h2 class="text-sm font-semibold text-foreground">{{ column.label }}</h2>

          <div
            v-if="column.items.length"
            class="flex flex-col gap-2 rounded-lg border border-border bg-card p-2"
          >
            <div
              v-for="item in column.items"
              :key="item.id"
              class="flex flex-col gap-1.5 rounded-md border border-transparent bg-background px-3 py-2.5 transition-colors hover:border-border"
              data-roadmap-card
            >
              <RouterLink :to="`/roadmap/${item.id}`" class="flex flex-col gap-1.5">
                <span class="block text-sm font-medium text-foreground">{{ item.title }}</span>
                <span
                  class="text-muted-foreground flex flex-wrap items-center gap-x-2 gap-y-1 text-xs"
                >
                  <span>优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}</span>
                  <template v-if="item.assignees.length">
                    <span aria-hidden="true">·</span>
                    <span data-roadmap-assignees>指派 {{ item.assignees.join('、') }}</span>
                  </template>
                  <span aria-hidden="true">·</span>
                  <span :title="formatDateTime(item.updated_at)">
                    更新于 {{ formatRelative(item.updated_at) }}
                  </span>
                </span>
              </RouterLink>
              <div v-if="isAdmin" class="flex flex-wrap items-center gap-2" data-roadmap-actions>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  :disabled="busyId === item.id"
                  @click="toggleClaim(item)"
                >
                  {{ item.assigned_to_me ? '退出' : '认领' }}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  :disabled="busyId === item.id"
                  @click="openEditor(item.id)"
                >
                  编辑
                </Button>
              </div>
            </div>
          </div>
          <p v-else class="text-muted-foreground text-xs">这一栏暂时是空的。</p>

          <template v-if="column.key === 'completed'">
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
          </template>
        </section>
      </div>
    </template>

    <p v-if="actionError" class="inline-error">
      <span>{{ actionError }}</span>
    </p>

    <RequirementEditorDialog v-model:open="editorOpen" :requirement-id="editorId" @saved="load" />
  </div>
</template>
