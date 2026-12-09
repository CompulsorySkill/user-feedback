<script setup lang="ts">
import { IconArrowLeft, IconLoader2, IconRefresh } from '@tabler/icons-vue';
import { onMounted, ref, watch } from 'vue';
import { RouterLink, useRoute } from 'vue-router';

import { ApiError } from '@/api/client';
import { getRoadmapItem } from '@/api/roadmap';
import type { RoadmapDetail } from '@/api/types';
import CategoryBadge from '@/components/CategoryBadge.vue';
import RichTextRenderer from '@/components/RichTextRenderer.vue';
import { Button, buttonVariants } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { REQUIREMENT_PRIORITY_LABELS, REQUIREMENT_STATUS_LABELS } from '@/utils/category';

const route = useRoute();

const item = ref<RoadmapDetail | null>(null);
const loading = ref(true);
const loadingMore = ref(false);
const notFound = ref(false);
const errorMessage = ref('');

async function load(): Promise<void> {
  loading.value = true;
  notFound.value = false;
  errorMessage.value = '';
  try {
    item.value = await getRoadmapItem(String(route.params.id));
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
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
    errorMessage.value = error instanceof ApiError ? error.message : '加载更多失败。';
  } finally {
    loadingMore.value = false;
  }
}

onMounted(load);
watch(() => route.params.id, load);
</script>

<template>
  <div class="container">
    <header class="page-header">
      <RouterLink
        to="/roadmap"
        data-slot="button"
        :class="buttonVariants({ variant: 'ghost', size: 'lg' })"
      >
        <IconArrowLeft :size="15" :stroke-width="2" /> 返回路线图
      </RouterLink>
    </header>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载…
    </p>

    <Empty v-else-if="notFound" data-roadmap-missing>
      <EmptyHeader>
        <EmptyTitle>这个需求项不存在或已下线。</EmptyTitle>
      </EmptyHeader>
    </Empty>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" variant="outline" size="lg" @click="load">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <template v-else-if="item">
      <header class="flex flex-col gap-2">
        <h1 class="text-2xl font-semibold tracking-tight">{{ item.title }}</h1>
        <div class="text-muted-foreground flex flex-wrap items-center gap-3 text-xs">
          <span>{{ REQUIREMENT_STATUS_LABELS[item.status] }}</span>
          <span>优先级 {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}</span>
        </div>
      </header>

      <section v-if="item.content" class="rich-text mt-6">
        <RichTextRenderer :node="item.content" />
      </section>

      <section v-if="item.related_posts.length" class="mt-8 flex flex-col gap-2">
        <h2 class="text-sm font-semibold text-foreground">相关反馈</h2>
        <ul class="flex flex-col gap-1.5">
          <li v-for="post in item.related_posts" :key="post.post_id">
            <RouterLink
              :to="`/post/${post.post_id}`"
              class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-1.5 text-sm hover:bg-accent"
            >
              <span class="font-medium text-foreground">{{ post.title }}</span>
              <span class="text-muted-foreground text-xs">{{ post.board_slug }}</span>
              <CategoryBadge :category="post.category" />
            </RouterLink>
          </li>
        </ul>
        <Button
          v-if="item.related_next_cursor"
          type="button"
          variant="ghost"
          size="lg"
          :disabled="loadingMore"
          @click="loadMorePosts"
        >
          <IconLoader2 v-if="loadingMore" class="spin" :size="15" :stroke-width="2" />
          {{ loadingMore ? '加载中…' : '加载更多' }}
        </Button>
      </section>
    </template>
  </div>
</template>
