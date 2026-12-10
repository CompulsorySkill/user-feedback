<script setup lang="ts">
import { IconLoader2 } from '@tabler/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';

import { listBoards } from '@/api/boards';
import { ApiError } from '@/api/client';
import { getPostNeighbors } from '@/api/posts';
import type { Board, PostNeighbor } from '@/api/types';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';

const props = defineProps<{ postId: string; postTitle: string; boardSlug: string }>();

// reka 的 SelectItem 不接受空值，用哨兵表示「所有看板」，取接口参数时再翻成 null。
const ALL_BOARDS = 'all';

const boards = ref<Board[]>([]);
const selected = ref<string>(ALL_BOARDS);
const previous = ref<PostNeighbor[]>([]);
const next = ref<PostNeighbor[]>([]);
const loading = ref(true);
const errorMessage = ref('');

const allHref = computed(() =>
  selected.value === ALL_BOARDS ? '/b' : `/b/${encodeURIComponent(selected.value)}`,
);
// 筛到别的看板时当前这条并不在该看板里，中间那行就不该出现。
const showCurrent = computed(
  () => selected.value === ALL_BOARDS || selected.value === props.boardSlug,
);

async function loadNeighbors(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  try {
    const window = await getPostNeighbors(
      props.postId,
      selected.value === ALL_BOARDS ? null : selected.value,
    );
    previous.value = window.previous;
    next.value = window.next;
  } catch (error) {
    previous.value = [];
    next.value = [];
    errorMessage.value = error instanceof ApiError ? error.message : '加载失败，请稍后重试。';
  } finally {
    loading.value = false;
  }
}

onMounted(async () => {
  // 看板下拉的候选只跟身份有关，切换筛选项时不再重复拉。
  try {
    boards.value = await listBoards();
  } catch {
    boards.value = [];
  }
  await loadNeighbors();
});

watch(selected, () => void loadNeighbors());
</script>

<template>
  <section class="flex flex-col gap-2" aria-label="意见反馈列表">
    <h2 class="sidebar-title">意见反馈</h2>
    <Select v-model="selected">
      <SelectTrigger size="sm" class="w-full" aria-label="按看板筛选">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all" size="sm">所有看板</SelectItem>
        <SelectItem v-for="board in boards" :key="board.slug" :value="board.slug" size="sm">
          {{ board.name }}
        </SelectItem>
      </SelectContent>
    </Select>

    <p v-if="loading" class="px-2.5 py-1.5 text-xs text-muted-foreground">
      <IconLoader2 class="spin inline" :size="12" :stroke-width="2" /> 正在加载…
    </p>

    <Empty v-else-if="errorMessage" class="p-4" data-empty-sidebar-posts>
      <EmptyHeader>
        <EmptyTitle>{{ errorMessage }}</EmptyTitle>
      </EmptyHeader>
    </Empty>

    <template v-else-if="previous.length || next.length || showCurrent">
      <ul class="flex flex-col gap-0.5">
        <li v-for="item in previous" :key="item.id">
          <RouterLink
            :to="`/post/${item.id}`"
            :title="item.title"
            class="block truncate rounded-md px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            {{ item.title }}
          </RouterLink>
        </li>
        <li v-if="showCurrent" class="rounded-md bg-primary/10 px-2.5 py-1.5">
          <span class="block truncate text-xs font-semibold text-primary" aria-current="page">
            {{ props.postTitle }}
          </span>
        </li>
        <li v-for="item in next" :key="item.id">
          <RouterLink
            :to="`/post/${item.id}`"
            :title="item.title"
            class="block truncate rounded-md px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            {{ item.title }}
          </RouterLink>
        </li>
      </ul>
      <RouterLink :to="allHref" class="px-2.5 text-xs text-muted-foreground hover:text-foreground">
        查看全部 →
      </RouterLink>
    </template>

    <Empty v-else class="p-4" data-empty-sidebar-posts>
      <EmptyHeader>
        <EmptyTitle>这里还没有其他反馈。</EmptyTitle>
      </EmptyHeader>
    </Empty>
  </section>
</template>
