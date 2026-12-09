<script setup lang="ts">
import {
  IconArrowLeft,
  IconEdit,
  IconLink,
  IconLoader2,
  IconMessage,
  IconRefresh,
  IconTrash,
} from '@tabler/icons-vue';
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { ApiError } from '@/api/client';
import { deletePost, getPost } from '@/api/posts';
import type { PostDetail } from '@/api/types';
import AuthorTag from '@/components/AuthorTag.vue';
import CategoryBadge from '@/components/CategoryBadge.vue';
import CommentSection from '@/components/CommentSection.vue';
import PostCategoryControl from '@/components/PostCategoryControl.vue';
import PostTimeline from '@/components/PostTimeline.vue';
import RelatedRequirements from '@/components/RelatedRequirements.vue';
import RichTextRenderer from '@/components/RichTextRenderer.vue';
import TagList from '@/components/TagList.vue';
import { Button, buttonVariants } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import VoteButton from '@/components/VoteButton.vue';
import { useConfirm } from '@/composables/useConfirm';
import { useReloadOnIdentityChange } from '@/composables/useReloadOnIdentityChange';
import { useAuthStore } from '@/stores/auth';
import { formatDate, formatDateTime, formatRelative } from '@/utils/date';

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const confirm = useConfirm();
const post = ref<PostDetail | null>(null);
const loading = ref(true);
const errorMessage = ref('');
const deleting = ref(false);
const actionError = ref('');

const isClosed = computed(() => post.value?.status === 'closed');
const canEdit = computed(() => post.value?.can_edit ?? false);
// 看板层面的「参与」许可（发布 / 投票 / 评论合一）；反馈关闭仍然单独冻结。
const canAct = computed(() => Boolean(post.value?.can_act) && !isClosed.value);

function onPostUpdated(updated: PostDetail): void {
  post.value = updated;
}

async function removePost(): Promise<void> {
  if (!post.value || deleting.value) return;
  if (
    !(await confirm({
      title: '确认删除这条反馈？',
      message: '其评论与投票会一并删除，且不可恢复。',
    }))
  )
    return;
  deleting.value = true;
  actionError.value = '';
  const boardSlug = post.value.board.slug;
  try {
    await deletePost(post.value.id);
    await router.push(`/b/${boardSlug}`);
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '删除失败，请稍后重试。';
  } finally {
    deleting.value = false;
  }
}

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  post.value = null;
  try {
    post.value = await getPost(String(route.params.id ?? ''));
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError
        ? error.status === 404
          ? '这条反馈不存在或你无权查看。'
          : error.message
        : '加载失败，请稍后重试。';
  } finally {
    loading.value = false;
  }
}

watch(() => route.params.id, load, { immediate: true });
// 身份变化会影响 can_act 与可读性，重新取一次详情。
useReloadOnIdentityChange(() => void load());
</script>

<template>
  <div class="container">
    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载反馈…
    </p>

    <template v-else-if="post">
      <RouterLink :to="`/b/${post.board.slug}`" class="back-link">
        <IconArrowLeft :size="15" :stroke-width="2" /> {{ post.board.name }}
      </RouterLink>

      <div class="post-detail-layout">
        <aside class="post-detail-side" aria-label="同看板其他反馈">
          <h2 class="sidebar-title">同看板反馈</h2>
          <ul v-if="post.previous.length || post.next.length" class="post-neighbors">
            <li v-for="item in post.previous" :key="item.id">
              <RouterLink :to="`/post/${item.id}`" :title="item.title">
                {{ item.title }}
              </RouterLink>
            </li>
            <li class="post-neighbor-current" aria-current="page">{{ post.title }}</li>
            <li v-for="item in post.next" :key="item.id">
              <RouterLink :to="`/post/${item.id}`" :title="item.title">
                {{ item.title }}
              </RouterLink>
            </li>
          </ul>
          <Empty v-else class="p-4" data-empty-neighbors>
            <EmptyHeader>
              <EmptyTitle>该看板还没有其他反馈。</EmptyTitle>
            </EmptyHeader>
          </Empty>
        </aside>

        <div class="post-detail-main">
          <article class="post-detail">
            <header class="post-detail-head">
              <div class="post-badges">
                <CategoryBadge :category="post.category" />
                <span class="post-time" :title="formatDateTime(post.created_at)">
                  {{ formatDate(post.created_at) }}
                </span>
              </div>
              <h1>{{ post.title }}</h1>
              <TagList v-if="post.tags.length" :tags="post.tags" class="post-detail-tags" />
              <div class="post-detail-meta">
                <AuthorTag :post="post" />
                <span class="meta-item">
                  <IconMessage :size="15" :stroke-width="1.8" />
                  {{ post.comment_count }} 条评论
                </span>
                <span class="meta-item subtle" :title="formatDateTime(post.updated_at)">
                  更新于 {{ formatRelative(post.updated_at) }}
                </span>
              </div>
              <div class="post-detail-actions">
                <PostCategoryControl :post="post" @updated="onPostUpdated" />
                <RouterLink
                  v-if="canEdit"
                  :to="`/post/${post.id}/edit`"
                  data-slot="button"
                  :class="buttonVariants({ variant: 'outline', size: 'lg' })"
                >
                  <IconEdit :size="15" :stroke-width="2" />
                  编辑反馈
                </RouterLink>
                <Button
                  v-if="auth.isAdmin"
                  type="button"
                  :disabled="deleting"
                  @click="removePost"
                  variant="destructive"
                  size="lg"
                  class="border-destructive/30"
                >
                  <IconLoader2 v-if="deleting" class="spin" :size="15" :stroke-width="2" />
                  <IconTrash v-else :size="15" :stroke-width="2" />
                  删除反馈
                </Button>
              </div>
              <p v-if="actionError" class="inline-error">{{ actionError }}</p>
            </header>

            <div v-if="isClosed" class="notice notice-closed">
              该反馈已关闭，不再接受新的投票与评论；历史内容仍然保留。
            </div>
            <section class="rich-text">
              <RichTextRenderer :node="post.content" />
            </section>

            <!-- 联系方式：服务端只对作者与管理员返回，有值即代表当前身份可读。 -->
            <section
              v-if="post.contact"
              class="mt-6 rounded-lg border border-border bg-secondary px-4 py-3"
            >
              <p class="font-semibold text-muted-foreground">联系方式</p>
              <p class="mt-1 break-words whitespace-pre-line text-foreground">{{ post.contact }}</p>
            </section>

            <section v-if="post.references.length" class="changelog-attachments">
              <h2>引用的反馈</h2>
              <RouterLink
                v-for="item in post.references"
                :key="item.id"
                :to="`/post/${item.id}`"
                class="attachment-item"
              >
                <span class="attachment-icon">
                  <IconLink :size="18" :stroke-width="1.8" />
                </span>
                <span class="attachment-main">
                  <span class="attachment-name">{{ item.title }}</span>
                </span>
              </RouterLink>
            </section>

            <details v-if="post.environment" class="env-panel">
              <summary>发布者附带的浏览器 / 操作系统信息</summary>
              <dl class="env-grid">
                <div v-if="post.environment.user_agent">
                  <dt>User Agent</dt>
                  <dd>{{ post.environment.user_agent }}</dd>
                </div>
                <div v-if="post.environment.platform">
                  <dt>平台</dt>
                  <dd>{{ post.environment.platform }}</dd>
                </div>
                <div v-if="post.environment.language">
                  <dt>语言</dt>
                  <dd>{{ post.environment.language }}</dd>
                </div>
                <div v-if="post.environment.viewport">
                  <dt>视口</dt>
                  <dd>{{ post.environment.viewport }}</dd>
                </div>
                <div v-if="post.environment.timezone">
                  <dt>时区</dt>
                  <dd>{{ post.environment.timezone }}</dd>
                </div>
              </dl>
            </details>

            <footer class="post-detail-foot">
              <span class="action-hint">
                {{
                  isClosed
                    ? '反馈已关闭'
                    : canAct
                      ? '匿名即可投票 · 评论支持 3 层回复'
                      : '该看板当前不允许你的身份参与'
                }}
              </span>
              <VoteButton :post-id="post.id" :initial-count="post.vote_count" :disabled="!canAct" />
            </footer>
          </article>

          <CommentSection
            :post-id="post.id"
            :closed="!canAct"
            :closed-hint="isClosed ? undefined : '该看板当前不允许你的身份参与'"
            @count="post.comment_count = $event"
          />
        </div>

        <aside class="post-detail-side flex flex-col gap-4" aria-label="进度与相关需求项">
          <PostTimeline :post="post" @updated="onPostUpdated" />
          <RelatedRequirements :post="post" @updated="onPostUpdated" />
        </aside>
      </div>
    </template>

    <div v-else class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" @click="load" variant="ghost" size="lg">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>
  </div>
</template>
