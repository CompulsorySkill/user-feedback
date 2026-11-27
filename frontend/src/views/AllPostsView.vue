<script setup lang="ts">
import { IconPlus } from '@tabler/icons-vue';
import { computed, onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';

import { listBoards } from '@/api/boards';
import { ApiError } from '@/api/client';
import type { Board } from '@/api/types';
import BoardLayout from '@/components/BoardLayout.vue';
import PostFeed from '@/components/PostFeed.vue';
import { buttonVariants } from '@/components/ui/button';
import { useReloadOnIdentityChange } from '@/composables/useReloadOnIdentityChange';

const boards = ref<Board[]>([]);
const loading = ref(true);
const errorMessage = ref('');

const totalCount = computed(() => boards.value.reduce((sum, item) => sum + item.post_count, 0));
const state = computed<'loading' | 'error' | 'ready'>(() => {
  if (loading.value) return 'loading';
  return errorMessage.value ? 'error' : 'ready';
});

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  try {
    boards.value = await listBoards();
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError ? error.message : '无法加载看板，请确认后端已启动。';
  } finally {
    loading.value = false;
  }
}

onMounted(load);
useReloadOnIdentityChange(() => void load());
</script>

<template>
  <BoardLayout
    :state="state"
    :boards="boards"
    :total-count="totalCount"
    :error-message="errorMessage"
    loading-text="正在加载看板…"
    @retry="load"
  >
    <template #header>
      <div class="board-header-main">
        <h1>全部反馈</h1>
        <div class="board-meta">
          <span>{{ totalCount }} 条反馈</span>
          <span>{{ boards.length }} 个看板</span>
        </div>
      </div>
      <RouterLink
        to="/new"
        data-slot="button"
        :class="buttonVariants({ variant: 'default', size: 'lg' })"
      >
        <IconPlus :size="16" :stroke-width="2" />
        发布反馈
      </RouterLink>
    </template>

    <PostFeed show-board />
  </BoardLayout>
</template>
