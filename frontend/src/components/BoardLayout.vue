<script setup lang="ts">
import { IconLoader2, IconRefresh } from '@tabler/icons-vue';

import type { Board } from '@/api/types';
import BoardSidebar from '@/components/BoardSidebar.vue';
import { Button } from '@/components/ui/button';

// 「侧栏 + 页头 + 信息流」是全部反馈页与单看板页共用的骨架，只把页头内容交给调用方。
withDefaults(
  defineProps<{
    state: 'loading' | 'error' | 'ready';
    boards: Board[];
    totalCount: number;
    activeSlug?: string | null;
    errorMessage?: string;
    loadingText?: string;
  }>(),
  { activeSlug: null, errorMessage: '', loadingText: '正在加载…' },
);

const emit = defineEmits<{ retry: [] }>();
</script>

<template>
  <div class="container">
    <p v-if="state === 'loading'" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> {{ loadingText }}
    </p>

    <div v-else-if="state === 'error'" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" variant="ghost" size="lg" @click="emit('retry')">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <div v-else class="board-layout" :class="{ 'board-layout-single': !boards.length }">
      <BoardSidebar :boards="boards" :active-slug="activeSlug" :total-count="totalCount" />

      <div class="board-main">
        <header class="board-header">
          <slot name="header" />
        </header>

        <slot />
      </div>
    </div>
  </div>
</template>
