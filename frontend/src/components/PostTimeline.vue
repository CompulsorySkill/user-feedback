<script setup lang="ts">
import type { PostDetail, PostTimelineEvent } from '@/api/types';
import { categoryLabel } from '@/utils/category';
import { formatDateTime, formatRelative } from '@/utils/date';

const props = defineProps<{ post: PostDetail }>();

function eventLabel(event: PostTimelineEvent): string {
  if (event.event_type === 'created') return '提出反馈';
  if (event.event_type === 'closed_by_author') return '作者关闭';
  if (event.event_type === 'reopened') return '重新打开';
  if (event.event_type === 'edited') return '编辑反馈';
  return event.to_status ? `分类：${categoryLabel(event.to_status)}` : '分类更新';
}

function actorVerb(event: PostTimelineEvent): string {
  if (event.event_type === 'created') return '提出';
  if (event.event_type === 'closed_by_author') return '关闭了反馈';
  if (event.event_type === 'reopened') return '重新打开了反馈';
  if (event.event_type === 'edited') return '修改';
  return '修改分类';
}
</script>

<template>
  <section
    class="rounded-lg border border-border bg-card p-4"
    aria-labelledby="post-timeline-title"
  >
    <h2 id="post-timeline-title" class="text-sm font-semibold text-foreground">进度时间线</h2>

    <div
      v-if="post.closed_at"
      class="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md bg-muted/50 px-3 py-2 text-xs text-muted-foreground"
    >
      <span>作者已于 {{ formatDateTime(post.closed_at) }} 关闭这条反馈。</span>
      <span v-if="!post.can_reopen" class="text-border">·</span>
      <span v-if="!post.can_reopen">管理员仍可重新打开。</span>
    </div>

    <ol v-if="post.timeline.length" class="relative mt-4 space-y-4 border-l border-border pl-5">
      <li v-for="event in post.timeline" :key="event.id" class="relative">
        <span
          class="absolute -left-[25px] top-1.5 size-2 rounded-full bg-primary ring-4 ring-card"
          aria-hidden="true"
        ></span>
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-sm font-medium text-foreground">{{ eventLabel(event) }}</span>
          <time
            class="ml-auto text-xs text-muted-foreground"
            :title="formatDateTime(event.created_at)"
          >
            {{ formatRelative(event.created_at) }}
          </time>
        </div>
        <p class="mt-1 text-xs text-muted-foreground">
          {{ event.actor_name || '系统' }} {{ actorVerb(event) }}
        </p>
      </li>
    </ol>
    <p v-else class="mt-3 text-xs text-muted-foreground">暂无进度记录。</p>
  </section>
</template>
