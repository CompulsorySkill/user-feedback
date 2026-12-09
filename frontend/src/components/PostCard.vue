<script setup lang="ts">
import { IconMessage } from '@tabler/icons-vue';
import { RouterLink } from 'vue-router';

import type { PostSummary } from '@/api/types';
import AuthorTag from '@/components/AuthorTag.vue';
import CategoryBadge from '@/components/CategoryBadge.vue';
import TagList from '@/components/TagList.vue';
import VoteButton from '@/components/VoteButton.vue';
import { formatDateTime, formatRelative } from '@/utils/date';

withDefaults(defineProps<{ post: PostSummary; showBoard?: boolean; compact?: boolean }>(), {
  showBoard: false,
  compact: false,
});
</script>

<template>
  <article
    :class="
      compact
        ? 'flex items-center gap-2.5 rounded-lg border border-border bg-card px-3.5 py-2.5 transition-colors hover:border-input hover:shadow-[var(--shadow)]'
        : 'post-card'
    "
    :data-slot="compact ? 'compact-post' : undefined"
  >
    <!-- 紧凑形态（首页「最近反馈」）：一行放下状态 / 标题 / 看板 / 时间 / 评论数。
         摘要、标签、作者、投票都留给反馈列表页。样式走 Tailwind 而非旧 .post-card，
         因为 style.css 里的旧类未进 @layer，会盖掉工具类。 -->
    <template v-if="compact">
      <CategoryBadge :category="post.category" />
      <RouterLink
        data-slot="compact-post-title"
        :to="`/post/${post.id}`"
        class="group min-w-0 flex-1"
      >
        <h3 class="truncate font-semibold group-hover:text-primary">{{ post.title }}</h3>
      </RouterLink>
      <span class="flex flex-none items-center gap-2.5 text-xs text-muted-foreground">
        <RouterLink
          v-if="showBoard"
          data-slot="compact-post-board"
          :to="`/b/${post.board_slug}`"
          class="rounded-full border border-border bg-secondary px-2 py-px hover:border-primary hover:text-primary"
          :title="`前往看板：${post.board_name}`"
        >
          {{ post.board_name }}
        </RouterLink>
        <span class="tabular-nums" :title="formatDateTime(post.created_at)">
          {{ formatRelative(post.created_at) }}
        </span>
        <span class="flex items-center gap-1 tabular-nums" :title="`${post.comment_count} 条评论`">
          <IconMessage :size="14" :stroke-width="1.8" />
          {{ post.comment_count }}
        </span>
      </span>
    </template>

    <template v-else>
      <div class="post-card-head">
        <CategoryBadge :category="post.category" />
        <RouterLink
          v-if="showBoard"
          :to="`/b/${post.board_slug}`"
          class="post-board-chip"
          :title="`前往看板：${post.board_name}`"
        >
          {{ post.board_name }}
        </RouterLink>
        <span class="post-time" :title="formatDateTime(post.created_at)">
          {{ formatRelative(post.created_at) }}
        </span>
      </div>

      <RouterLink :to="`/post/${post.id}`" class="post-title-link">
        <h3>{{ post.title }}</h3>
      </RouterLink>

      <p v-if="post.excerpt" class="post-excerpt">{{ post.excerpt }}</p>

      <TagList v-if="post.tags.length" :tags="post.tags" class="post-card-tags" />

      <div class="post-card-foot">
        <div class="post-card-meta">
          <AuthorTag :post="post" />
          <span class="meta-item">
            <IconMessage :size="14" :stroke-width="1.8" />
            {{ post.comment_count }} 条评论
          </span>
        </div>
        <VoteButton :post-id="post.id" :initial-count="post.vote_count" compact />
      </div>
    </template>
  </article>
</template>
