<script setup lang="ts">
import { IconLoader2, IconPlus, IconRefresh, IconTrash } from '@tabler/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { ApiError } from '@/api/client';
import {
  claimRequirement,
  deleteRequirement,
  listRequirements,
  unclaimRequirement,
} from '@/api/requirements';
import type {
  AdminUserItem,
  RequirementPriority,
  RequirementStatus,
  RequirementSummary,
} from '@/api/types';
import { listAdminUsers } from '@/api/users';
import RequirementEditorDialog from '@/components/RequirementEditorDialog.vue';
import { Button } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useConfirm } from '@/composables/useConfirm';
import { useAuthStore } from '@/stores/auth';
import {
  PRIORITY_ORDER,
  REQUIREMENT_PRIORITY_LABELS,
  REQUIREMENT_STATUS_LABELS,
} from '@/utils/category';
import { formatDateTime } from '@/utils/date';

const PAGE_SIZE = 30;

type ViewMode = 'board' | 'list';
type AssigneeFilter = 'any' | 'me' | 'unassigned';

const route = useRoute();
const router = useRouter();
const confirm = useConfirm();
const auth = useAuthStore();

const requirements = ref<RequirementSummary[]>([]);
const admins = ref<AdminUserItem[]>([]);
const nextCursor = ref<string | null>(null);
const loading = ref(true);
const loadingMore = ref(false);
const errorMessage = ref('');
const actionError = ref('');
const busyId = ref<string | null>(null);

const view = computed<ViewMode>(() => (route.query.view === 'list' ? 'list' : 'board'));
const priorityFilter = ref<'all' | RequirementPriority>('all');
const assigneeFilter = ref<AssigneeFilter>('any');
const publicFilter = ref<'all' | 'public' | 'private'>('all');
const searchInput = ref('');

const hasFilter = computed(
  () =>
    priorityFilter.value !== 'all' ||
    assigneeFilter.value !== 'any' ||
    publicFilter.value !== 'all' ||
    searchInput.value.trim() !== '',
);

const columns = computed(() =>
  (['planned', 'started', 'completed'] as RequirementStatus[]).map((status) => ({
    status,
    label: REQUIREMENT_STATUS_LABELS[status],
    items: requirements.value.filter((item) => item.status === status),
  })),
);

function currentQuery(cursor: string | null = null) {
  return {
    limit: PAGE_SIZE,
    ...(cursor ? { before: cursor } : {}),
    priority: priorityFilter.value === 'all' ? null : [priorityFilter.value],
    assignee: assigneeFilter.value,
    isPublic: publicFilter.value === 'all' ? null : publicFilter.value === 'public',
    q: searchInput.value.trim() || null,
  };
}

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  try {
    const page = await listRequirements(currentQuery());
    requirements.value = page.items;
    nextCursor.value = page.next_cursor;
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载需求项失败。';
  } finally {
    loading.value = false;
  }
}

async function loadMore(): Promise<void> {
  if (!nextCursor.value || loadingMore.value) return;
  loadingMore.value = true;
  try {
    const page = await listRequirements(currentQuery(nextCursor.value));
    const seen = new Set(requirements.value.map((item) => item.id));
    requirements.value = [...requirements.value, ...page.items.filter((i) => !seen.has(i.id))];
    nextCursor.value = page.next_cursor;
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '加载更多失败。';
  } finally {
    loadingMore.value = false;
  }
}

function setView(value: ViewMode): void {
  void router.replace({ query: { ...route.query, view: value === 'list' ? 'list' : undefined } });
}

function onPriorityChange(value: unknown): void {
  priorityFilter.value = String(value ?? 'all') as 'all' | RequirementPriority;
  void load();
}

function onAssigneeChange(value: unknown): void {
  assigneeFilter.value = String(value ?? 'any') as AssigneeFilter;
  void load();
}

function onPublicChange(value: unknown): void {
  publicFilter.value = String(value ?? 'all') as 'all' | 'public' | 'private';
  void load();
}

function search(): void {
  void load();
}

async function reset(): Promise<void> {
  priorityFilter.value = 'all';
  assigneeFilter.value = 'any';
  publicFilter.value = 'all';
  searchInput.value = '';
  await load();
}

/** 编辑区从独立页面改成弹窗：路由只当「开关」，地址仍可收藏与分享。 */
const editorOpen = computed({
  get: () => route.name === 'admin-roadmap-new' || route.name === 'admin-roadmap-edit',
  set: (value: boolean) => {
    if (!value) void closeEditor();
  },
});
const editorId = computed(() =>
  route.name === 'admin-roadmap-edit' ? String(route.params.id) : null,
);
const editorPrefillPostId = computed(() =>
  route.name === 'admin-roadmap-new' && typeof route.query.post === 'string'
    ? route.query.post
    : null,
);

function openEditor(id?: string, postId?: string): void {
  void router.push(
    id
      ? { name: 'admin-roadmap-edit', params: { id } }
      : { name: 'admin-roadmap-new', query: postId ? { post: postId } : {} },
  );
}

async function closeEditor(): Promise<void> {
  await router.replace({
    name: 'admin-roadmap',
    query: route.query.view === 'list' ? { view: 'list' } : {},
  });
}

const authId = computed(() => auth.user?.id ?? null);

function isMine(item: RequirementSummary): boolean {
  return authId.value !== null && item.assignees.some((a) => a.user_id === authId.value);
}

async function toggleClaim(item: RequirementSummary): Promise<void> {
  if (busyId.value) return;
  busyId.value = item.id;
  actionError.value = '';
  try {
    await (isMine(item) ? unclaimRequirement(item.id) : claimRequirement(item.id));
    await load();
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '操作失败。';
  } finally {
    busyId.value = null;
  }
}

async function remove(item: RequirementSummary): Promise<void> {
  if (busyId.value) return;
  const suffix = item.is_public ? '它已发布到公开路线图，删除后公开页上一并消失。' : '';
  if (!(await confirm({ title: `删除需求项「${item.title}」？`, message: suffix }))) return;
  busyId.value = item.id;
  actionError.value = '';
  try {
    await deleteRequirement(item.id);
    await load();
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '删除失败。';
  } finally {
    busyId.value = null;
  }
}

onMounted(async () => {
  await load();
  try {
    const page = await listAdminUsers({ limit: 100 });
    admins.value = page.items;
  } catch {
    // 管理员名单只用于「是不是我」，拿不到不影响列表。
  }
});

watch(view, () => undefined);
</script>

<template>
  <div class="container">
    <header class="page-header flex flex-wrap items-center justify-end gap-3">
      <Button type="button" size="lg" @click="openEditor()">
        <IconPlus :size="15" :stroke-width="2" /> 新建需求项
      </Button>
    </header>

    <div class="admin-toolbar">
      <label class="admin-filter">
        <span class="field-label">标题</span>
        <Input
          v-model="searchInput"
          size="sm"
          maxlength="100"
          placeholder="搜索需求项…"
          aria-label="搜索需求项"
          class="min-w-[200px]"
          @keydown.enter.prevent="search"
        />
      </label>
      <label class="admin-filter">
        <span class="field-label">优先级</span>
        <Select :model-value="priorityFilter" @update:model-value="onPriorityChange">
          <SelectTrigger size="sm" class="min-w-[110px]" aria-label="按优先级筛选">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" size="sm">全部优先级</SelectItem>
            <SelectItem v-for="value in PRIORITY_ORDER" :key="value" :value="value" size="sm">
              {{ REQUIREMENT_PRIORITY_LABELS[value] }}
            </SelectItem>
          </SelectContent>
        </Select>
      </label>
      <label class="admin-filter">
        <span class="field-label">负责人</span>
        <Select :model-value="assigneeFilter" @update:model-value="onAssigneeChange">
          <SelectTrigger size="sm" class="min-w-[120px]" aria-label="按负责人筛选">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="any" size="sm">全部</SelectItem>
            <SelectItem value="me" size="sm">我</SelectItem>
            <SelectItem value="unassigned" size="sm">无人负责</SelectItem>
          </SelectContent>
        </Select>
      </label>
      <label class="admin-filter">
        <span class="field-label">公开</span>
        <Select :model-value="publicFilter" @update:model-value="onPublicChange">
          <SelectTrigger size="sm" class="min-w-[110px]" aria-label="按公开状态筛选">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" size="sm">全部</SelectItem>
            <SelectItem value="public" size="sm">已发布</SelectItem>
            <SelectItem value="private" size="sm">未发布</SelectItem>
          </SelectContent>
        </Select>
      </label>
      <Button type="button" variant="outline" size="lg" aria-label="搜索" @click="search">
        搜索
      </Button>
      <Button v-if="hasFilter" type="button" variant="ghost" size="lg" @click="reset">
        <IconRefresh :size="14" :stroke-width="2" /> 重置
      </Button>
      <span class="filter-bar-spacer" />
      <div class="flex items-center gap-1">
        <Button
          type="button"
          :variant="view === 'board' ? 'default' : 'ghost'"
          size="sm"
          @click="setView('board')"
        >
          看板
        </Button>
        <Button
          type="button"
          :variant="view === 'list' ? 'default' : 'ghost'"
          size="sm"
          @click="setView('list')"
        >
          列表
        </Button>
      </div>
    </div>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载需求项…
    </p>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" @click="load" variant="outline" size="lg">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <template v-else>
      <p v-if="actionError" class="inline-error">
        <span>{{ actionError }}</span>
      </p>

      <div v-if="view === 'board'" class="grid grid-cols-3 gap-4" data-requirement-board>
        <section
          v-for="column in columns"
          :key="column.status"
          class="flex min-w-0 flex-col gap-2"
          :aria-label="column.label"
        >
          <h2 class="text-muted-foreground text-xs font-medium">
            {{ column.label }} · {{ column.items.length }}
          </h2>
          <div
            v-for="item in column.items"
            :key="item.id"
            class="flex flex-col gap-1.5 rounded-lg border border-border bg-card px-3 py-2.5"
            data-requirement-card
          >
            <button
              type="button"
              class="text-left text-sm font-medium text-foreground hover:underline"
              @click="openEditor(item.id)"
            >
              {{ item.title }}
            </button>
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
              <span>优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}</span>
              <span>·</span>
              <span>{{ item.post_count }} 条反馈</span>
              <span v-if="item.is_public">· 已公开</span>
            </div>
            <div class="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                :disabled="busyId === item.id"
                @click="openEditor(item.id)"
              >
                编辑
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                :disabled="busyId === item.id"
                @click="toggleClaim(item)"
              >
                {{ isMine(item) ? '退出' : '认领' }}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                :disabled="busyId === item.id"
                @click="remove(item)"
              >
                <IconTrash :size="13" :stroke-width="2" /> 删除
              </Button>
            </div>
          </div>
          <p v-if="!column.items.length" class="text-muted-foreground text-xs">这一栏是空的。</p>
        </section>
      </div>

      <div v-else class="flex flex-col gap-2">
        <div
          v-for="item in requirements"
          :key="item.id"
          class="flex items-start gap-3 rounded-lg border border-border bg-card px-4 py-3"
          data-requirement-row
        >
          <div class="flex min-w-0 flex-1 flex-col gap-1">
            <button
              type="button"
              class="truncate text-left text-sm font-medium text-foreground hover:underline"
              @click="openEditor(item.id)"
            >
              {{ item.title }}
            </button>
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span>{{ REQUIREMENT_STATUS_LABELS[item.status] }}</span>
              <span>优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}</span>
              <span>{{ item.post_count }} 条反馈</span>
              <span v-if="item.is_public">已公开</span>
              <span v-else>未公开</span>
              <span>
                {{
                  item.assignees.length ? item.assignees.map((a) => a.name).join(' · ') : '无人负责'
                }}
              </span>
            </div>
          </div>
          <div class="flex shrink-0 items-center gap-2 text-xs">
            <span class="text-muted-foreground">{{ formatDateTime(item.updated_at) }}</span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              :disabled="busyId === item.id"
              @click="openEditor(item.id)"
            >
              编辑
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              :disabled="busyId === item.id"
              @click="toggleClaim(item)"
            >
              {{ isMine(item) ? '退出' : '认领' }}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              :disabled="busyId === item.id"
              @click="remove(item)"
            >
              <IconTrash :size="13" :stroke-width="2" />
            </Button>
          </div>
        </div>

        <Empty v-if="requirements.length === 0" data-empty-requirements>
          <EmptyHeader>
            <EmptyTitle>
              {{ hasFilter ? '没有符合筛选的需求项。' : '还没有需求项，先从反馈提取或新建一个。' }}
            </EmptyTitle>
          </EmptyHeader>
        </Empty>

        <div v-if="nextCursor" class="load-more">
          <Button type="button" :disabled="loadingMore" @click="loadMore" variant="ghost" size="lg">
            <IconLoader2 v-if="loadingMore" class="spin" :size="16" :stroke-width="2" />
            {{ loadingMore ? '加载中…' : '加载更多' }}
          </Button>
        </div>
      </div>
    </template>

    <RequirementEditorDialog
      v-model:open="editorOpen"
      :requirement-id="editorId"
      :prefill-post-id="editorPrefillPostId"
      @saved="load"
    />
  </div>
</template>
