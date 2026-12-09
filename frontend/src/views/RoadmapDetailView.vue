<script setup lang="ts">
import { IconArrowLeft, IconLoader2, IconRefresh } from '@tabler/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';
import { RouterLink, useRoute } from 'vue-router';

import { ApiError } from '@/api/client';
import { claimRequirement, setRequirementStatus, unclaimRequirement } from '@/api/requirements';
import { getRoadmapItem } from '@/api/roadmap';
import type { RoadmapDetail, RequirementStatus } from '@/api/types';
import CategoryBadge from '@/components/CategoryBadge.vue';
import RequirementEditorDialog from '@/components/RequirementEditorDialog.vue';
import RichTextRenderer from '@/components/RichTextRenderer.vue';
import { Button, buttonVariants } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { useAuthStore } from '@/stores/auth';
import { REQUIREMENT_PRIORITY_LABELS, ROADMAP_STATUS_LABELS } from '@/utils/category';
import { formatDate, formatDateTime, formatRelative } from '@/utils/date';

const route = useRoute();

const item = ref<RoadmapDetail | null>(null);
const loading = ref(true);
const loadingMore = ref(false);
const notFound = ref(false);
const errorMessage = ref('');
const moreError = ref('');

// 管理员在公开页直接操作，不用先去「站点管理」；非管理员这里什么都不渲染。
const auth = useAuthStore();
const isAdmin = computed(() => auth.isAdmin);
const acting = ref(false);
const actionError = ref('');
const editorOpen = ref(false);

// 阶段只有三段（没有 cancelled）：点表示「已经走到这里」，当前段之后置灰。
const STAGES = [
  { key: 'planned', label: ROADMAP_STATUS_LABELS.planned },
  { key: 'started', label: ROADMAP_STATUS_LABELS.started },
  { key: 'completed', label: ROADMAP_STATUS_LABELS.completed },
] as const;
const STAGE_INDEX: Record<string, number> = { planned: 0, started: 1, completed: 2 };

const stageIndex = computed(() => (item.value ? (STAGE_INDEX[item.value.status] ?? 0) : 0));
// 只有「进行中」用主色点亮，其余状态用中性色，避免三种颜色抢注意力。
const statusDot = computed(() =>
  item.value?.status === 'started' ? 'bg-primary' : 'bg-muted-foreground',
);

async function load(): Promise<void> {
  loading.value = true;
  notFound.value = false;
  errorMessage.value = '';
  try {
    item.value = await getRoadmapItem(String(route.params.id));
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      // 未公开与不存在同一处理：不确认「这里其实有个东西」。
      notFound.value = true;
    } else {
      errorMessage.value = error instanceof ApiError ? error.message : '无法加载这个需求项。';
    }
  } finally {
    loading.value = false;
  }
}

async function loadMorePosts(): Promise<void> {
  if (!item.value?.related_next_cursor || loadingMore.value) return;
  loadingMore.value = true;
  moreError.value = '';
  try {
    const page = await getRoadmapItem(String(route.params.id), item.value.related_next_cursor);
    const seen = new Set(item.value.related_posts.map((post) => post.post_id));
    item.value = {
      ...item.value,
      related_posts: [
        ...item.value.related_posts,
        ...page.related_posts.filter((post) => !seen.has(post.post_id)),
      ],
      related_next_cursor: page.related_next_cursor,
    };
  } catch (error) {
    moreError.value = error instanceof ApiError ? error.message : '加载更多失败。';
  } finally {
    loadingMore.value = false;
  }
}

onMounted(load);
watch(() => route.params.id, load);

/** 下一步能去哪里：只有三段，完成之后没有可点的推进。 */
const nextStatus = computed<{ target: RequirementStatus; label: string } | null>(() => {
  if (item.value?.status === 'planned') return { target: 'started', label: '进入进行中' };
  if (item.value?.status === 'started') return { target: 'completed', label: '标记完成' };
  return null;
});

async function act(run: () => Promise<unknown>): Promise<void> {
  if (acting.value) return;
  acting.value = true;
  actionError.value = '';
  try {
    await run();
    // 公开数据里只包含对外字段，改完重拉一次，指派 / 状态 / 认领态一起刷新。
    await load();
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '操作失败。';
  } finally {
    acting.value = false;
  }
}

function toggleClaim(): void {
  const current = item.value;
  if (!current) return;
  void act(() =>
    current.assigned_to_me ? unclaimRequirement(current.id) : claimRequirement(current.id),
  );
}

function advance(): void {
  const target = nextStatus.value;
  const current = item.value;
  if (!target || !current) return;
  void act(() => setRequirementStatus(current.id, target.target));
}
</script>

<template>
  <div class="container">
    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载…
    </p>

    <Empty v-else-if="notFound" data-roadmap-missing>
      <EmptyHeader>
        <EmptyTitle>这个需求项不存在或已下线。</EmptyTitle>
      </EmptyHeader>
      <RouterLink
        to="/roadmap"
        data-slot="button"
        :class="buttonVariants({ variant: 'outline', size: 'lg' })"
      >
        返回路线图
      </RouterLink>
    </Empty>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" variant="outline" size="lg" @click="load">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <template v-else-if="item">
      <RouterLink to="/roadmap" class="back-link">
        <IconArrowLeft :size="15" :stroke-width="2" /> 路线图
      </RouterLink>

      <!-- 左侧要塞卡片（标题 + 看板 + 分类），把共用的 200px 列宽放宽一点，不然标题只剩几个字。 -->
      <div class="post-detail-layout" style="grid-template-columns: 260px minmax(0, 1fr) 260px">
        <aside class="post-detail-side" aria-label="相关反馈">
          <h2 class="sidebar-title">相关反馈</h2>
          <div v-if="item.related_posts.length" class="flex flex-col gap-2" data-related-posts>
            <RouterLink
              v-for="post in item.related_posts"
              :key="post.post_id"
              :to="`/post/${post.post_id}`"
              class="flex flex-col gap-1.5 rounded-lg border border-border bg-card px-3 py-2.5 transition-colors hover:border-input"
              :title="post.title"
            >
              <span class="line-clamp-2 text-xs font-medium text-foreground">{{ post.title }}</span>
              <span
                class="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground"
              >
                <span>{{ post.board_name }}</span>
                <CategoryBadge :category="post.category" />
              </span>
            </RouterLink>
          </div>
          <Empty v-else class="p-4" data-empty-related>
            <EmptyHeader>
              <EmptyTitle>还没有关联的反馈。</EmptyTitle>
            </EmptyHeader>
          </Empty>
          <p v-if="moreError" class="inline-error mt-2 text-xs">
            <span>{{ moreError }}</span>
          </p>
          <Button
            v-if="item.related_next_cursor"
            type="button"
            variant="ghost"
            size="lg"
            class="mt-2"
            :disabled="loadingMore"
            @click="loadMorePosts"
          >
            <IconLoader2 v-if="loadingMore" class="spin" :size="15" :stroke-width="2" />
            {{ loadingMore ? '加载中…' : '加载更多' }}
          </Button>
        </aside>

        <div class="post-detail-main">
          <article class="post-detail">
            <header class="post-detail-head">
              <div class="post-badges">
                <span
                  class="inline-flex items-center gap-1.5 rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-foreground"
                  data-requirement-status
                >
                  <span class="size-1.5 rounded-full" :class="statusDot" />
                  {{ ROADMAP_STATUS_LABELS[item.status] }}
                </span>
                <span class="post-time" :title="formatDateTime(item.updated_at)">
                  {{ formatDate(item.updated_at) }}
                </span>
              </div>
              <h1>{{ item.title }}</h1>
              <div class="post-detail-meta">
                <span class="meta-item"
                  >优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}</span
                >
                <span v-if="item.assignees.length" class="meta-item" data-detail-assignees>
                  指派 {{ item.assignees.join('、') }}
                </span>
                <span class="meta-item subtle" :title="formatDateTime(item.updated_at)">
                  更新于 {{ formatRelative(item.updated_at) }}
                </span>
              </div>
            </header>

            <section v-if="item.content" class="rich-text">
              <RichTextRenderer :node="item.content" />
            </section>
            <p v-else class="rich-text text-muted-foreground">这个需求项还没有正文。</p>
          </article>
        </div>

        <aside class="post-detail-side" aria-label="进度">
          <section class="rounded-lg border border-border bg-card p-4">
            <h2 class="text-sm font-semibold text-foreground">进度</h2>
            <ol class="mt-3 flex flex-col gap-2" data-stage-track>
              <li
                v-for="(stage, index) in STAGES"
                :key="stage.key"
                class="flex items-center gap-2 text-xs"
                :class="index <= stageIndex ? 'text-foreground' : 'text-muted-foreground'"
              >
                <span
                  class="size-1.5 rounded-full"
                  :class="index <= stageIndex ? 'bg-primary' : 'bg-border'"
                />
                {{ stage.label }}
              </li>
            </ol>
            <p class="text-muted-foreground mt-3 text-xs" :title="formatDateTime(item.updated_at)">
              最后更新于 {{ formatRelative(item.updated_at) }}
            </p>
          </section>

          <section
            v-if="isAdmin"
            class="mt-4 flex flex-col gap-2 rounded-lg border border-border bg-card p-4"
            aria-label="管理员操作"
            data-admin-actions
          >
            <h2 class="text-sm font-semibold text-foreground">管理员操作</h2>
            <div class="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="lg"
                :disabled="acting"
                @click="toggleClaim"
              >
                {{ item.assigned_to_me ? '退出认领' : '认领' }}
              </Button>
              <Button v-if="nextStatus" type="button" size="lg" :disabled="acting" @click="advance">
                {{ nextStatus.label }}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="lg"
                :disabled="acting"
                @click="editorOpen = true"
              >
                编辑
              </Button>
            </div>
            <p v-if="actionError" class="text-xs text-destructive">{{ actionError }}</p>
          </section>
        </aside>
      </div>

      <RequirementEditorDialog v-model:open="editorOpen" :requirement-id="item.id" @saved="load" />
    </template>
  </div>
</template>
