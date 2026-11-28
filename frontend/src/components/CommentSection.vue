<script setup lang="ts">
import { IconLoader2, IconRefresh, IconSend, IconX } from '@tabler/icons-vue';
import { computed, onMounted, ref } from 'vue';

import { ApiError } from '@/api/client';
import { createComment, deleteComment, listComments, type CommentItem } from '@/api/comments';
import CommentNode from '@/components/CommentNode.vue';
import PostEditor from '@/components/PostEditor.vue';
import { Button } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { useConfirm } from '@/composables/useConfirm';
import { useAuthStore } from '@/stores/auth';
import type { CommentNodeData } from '@/types/comment';
import {
  contentHasMedia,
  contentPlainText,
  contentTextLength,
  type JSONContent,
} from '@/types/content';

const confirm = useConfirm();

const props = defineProps<{ postId: string; closed: boolean; closedHint?: string }>();
const emit = defineEmits<{ count: [number] }>();

const auth = useAuthStore();

const items = ref<CommentItem[]>([]);
const loading = ref(true);
const error = ref('');
const submitting = ref(false);
const uploading = ref(false);
const draft = ref<JSONContent | null>(null);
const editor = ref<InstanceType<typeof PostEditor> | null>(null);
const replyTo = ref<CommentNodeData | null>(null);

const draftLength = computed(() => contentTextLength(draft.value));
const canSubmit = computed(
  () =>
    !submitting.value &&
    !uploading.value &&
    draftLength.value <= 2000 &&
    (contentPlainText(draft.value).trim().length > 0 || contentHasMedia(draft.value)),
);

const tree = computed<CommentNodeData[]>(() => {
  const nodes = new Map<string, CommentNodeData>();
  for (const item of items.value) {
    nodes.set(item.id, { ...item, children: [] });
  }
  const roots: CommentNodeData[] = [];
  for (const node of nodes.values()) {
    if (node.parent_id && nodes.has(node.parent_id)) {
      nodes.get(node.parent_id)!.children.push(node);
    } else {
      roots.push(node);
    }
  }
  return roots;
});

const replyLabel = computed(() => {
  if (!replyTo.value) return '';
  return replyTo.value.is_anonymous ? '匿名用户' : replyTo.value.author_name?.trim() || '用户';
});

async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    const response = await listComments(props.postId);
    items.value = response.items;
    emit('count', response.items.length);
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '评论加载失败';
  } finally {
    loading.value = false;
  }
}

function startReply(node: CommentNodeData): void {
  replyTo.value = node;
  editor.value?.focus();
}

async function submit(): Promise<void> {
  if (!draft.value || !canSubmit.value) return;

  submitting.value = true;
  error.value = '';
  try {
    await createComment(props.postId, {
      content: draft.value,
      parent_id: replyTo.value?.id ?? null,
    });
    editor.value?.clear();
    draft.value = null;
    replyTo.value = null;
    await load();
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '评论失败，请稍后重试';
  } finally {
    submitting.value = false;
  }
}

onMounted(load);

async function removeComment(node: CommentNodeData): Promise<void> {
  if (!(await confirm({ title: '确认删除这条评论？', message: '其下的回复会一并删除。' }))) return;
  error.value = '';
  try {
    await deleteComment(props.postId, node.id);
    await load();
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '删除失败，请稍后重试';
  }
}
</script>

<template>
  <section class="comments-section">
    <div class="comments-head">
      <h2>评论（{{ items.length }}）</h2>
      <button type="button" class="comment-action" :disabled="loading" @click="load">
        <IconRefresh :size="13" :stroke-width="2" />
        刷新
      </button>
    </div>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="15" :stroke-width="2" /> 正在加载评论…
    </p>

    <p v-else-if="error && items.length === 0" class="inline-error">{{ error }}</p>

    <Empty v-else-if="tree.length === 0" class="p-4" data-empty-comments>
      <EmptyHeader>
        <EmptyTitle>还没有评论，来补充第一条背景或复现步骤。</EmptyTitle>
      </EmptyHeader>
    </Empty>

    <div v-else class="comment-tree">
      <CommentNode
        v-for="node in tree"
        :key="node.id"
        :node="node"
        :depth="1"
        :can-delete="auth.isAdmin"
        @reply="startReply"
        @delete="removeComment"
      />
    </div>

    <form v-if="!closed" class="comment-form" @submit.prevent="submit">
      <div v-if="replyTo" class="reply-chip">
        回复 @{{ replyLabel }}
        <button type="button" class="reply-cancel" @click="replyTo = null">
          <IconX :size="12" :stroke-width="2" />
        </button>
      </div>
      <PostEditor
        ref="editor"
        scope="comment"
        aria-label="评论内容"
        placeholder="写下你的补充、复现步骤或看法（支持匿名）"
        @update:json="draft = $event"
        @update:uploading="uploading = $event"
      />
      <div class="comment-form-foot">
        <span class="muted">{{ draftLength }} / 2000</span>
        <Button type="submit" :disabled="!canSubmit" variant="default" size="lg">
          <IconLoader2 v-if="submitting" class="spin" :size="14" :stroke-width="2" />
          <IconSend v-else :size="14" :stroke-width="2" />
          发表评论
        </Button>
      </div>
      <p v-if="error" class="inline-error">{{ error }}</p>
    </form>

    <p v-else class="notice notice-closed">
      {{ props.closedHint ?? '反馈已关闭，不再接受新评论。' }}
    </p>
  </section>
</template>
