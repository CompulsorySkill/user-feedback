<script setup lang="ts">
import { IconPlus } from '@tabler/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';
import { RouterLink, useRoute } from 'vue-router';

import { getBoard, listBoards } from '@/api/boards';
import { ApiError } from '@/api/client';
import type { Board } from '@/api/types';
import BoardLayout from '@/components/BoardLayout.vue';
import PostFeed from '@/components/PostFeed.vue';
import { buttonVariants } from '@/components/ui/button';
import { useReloadOnIdentityChange } from '@/composables/useReloadOnIdentityChange';

const route = useRoute();

const boards = ref<Board[]>([]);
const board = ref<Board | null>(null);
const loading = ref(true);
const errorMessage = ref('');

const totalCount = computed(() => boards.value.reduce((sum, item) => sum + item.post_count, 0));
const state = computed<'loading' | 'error' | 'ready'>(() => {
  if (loading.value) return 'loading';
  return board.value ? 'ready' : 'error';
});

function slug(): string {
  return String(route.params.slug ?? '');
}

async function loadBoards(): Promise<void> {
  try {
    boards.value = await listBoards();
  } catch {
    boards.value = [];
  }
}

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  board.value = null;
  try {
    board.value = await getBoard(slug());
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError
        ? error.status === 404
          ? '看板不存在或未公开。'
          : error.message
        : '加载失败，请稍后重试。';
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  void loadBoards();
  void load();
});

watch(() => route.params.slug, load);
useReloadOnIdentityChange(() => {
  void loadBoards();
  void load();
});
</script>

<template>
  <BoardLayout
    :state="state"
    :boards="boards"
    :active-slug="board?.slug ?? null"
    :total-count="totalCount"
    :error-message="errorMessage"
    loading-text="正在加载反馈…"
    @retry="load"
  >
    <template #header>
      <div v-if="board" class="board-header-main">
        <span class="board-slug">/{{ board.slug }}</span>
        <h1>{{ board.name }}</h1>
        <p class="board-description">{{ board.description ?? '暂无描述' }}</p>
        <div class="board-meta">
          <span>{{ board.post_count }} 条反馈</span>
          <span v-if="board.can_act">可参与</span>
        </div>
      </div>
      <RouterLink
        v-if="board?.can_act"
        :to="`/b/${board.slug}/new`"
        data-slot="button"
        :class="buttonVariants({ variant: 'default', size: 'lg' })"
      >
        <IconPlus :size="16" :stroke-width="2" />
        发布反馈
      </RouterLink>
    </template>

    <PostFeed v-if="board" :board-slug="board.slug" />
  </BoardLayout>
</template>
