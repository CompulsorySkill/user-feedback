<script setup lang="ts">
import { IconLoader2, IconLock, IconLockOpen } from '@tabler/icons-vue';
import { computed, ref } from 'vue';

import { ApiError } from '@/api/client';
import { closePost, reopenPost, updatePostCategory } from '@/api/postActions';
import type { PostCategory, PostDetail } from '@/api/types';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useConfirm } from '@/composables/useConfirm';
import { categoryLabel } from '@/utils/category';

const confirm = useConfirm();

const props = defineProps<{ post: PostDetail }>();
const emit = defineEmits<{ updated: [post: PostDetail] }>();

const pending = ref(false);
const error = ref('');

/** reka 不允许空 value，「未分类」用 `none` 哨兵。 */
const NONE = 'none';
const options: Array<{ value: string; label: string }> = [
  { value: NONE, label: categoryLabel(null) },
  ...(
    ['backlog', 'planned', 'started', 'completed', 'not_planned', 'duplicate'] as PostCategory[]
  ).map((value) => ({ value, label: categoryLabel(value) })),
];

const selected = computed(() => props.post.category ?? NONE);

async function applyCategory(value: string): Promise<void> {
  const target = value === NONE ? null : (value as PostCategory);
  if (pending.value || target === props.post.category) return;
  if (
    target === 'duplicate' &&
    !(await confirm({
      title: '标记为重复？',
      message: '这条反馈会被关闭；需求项与评论不受影响。',
      confirmText: '标记重复',
    }))
  ) {
    return;
  }
  await run(() => updatePostCategory(props.post.id, target), '分类更新失败');
}

async function closeOwn(): Promise<void> {
  if (
    !(await confirm({
      title: '确认关闭这条反馈？',
      message: '关闭后不能自行重开，管理员仍可操作。',
      confirmText: '关闭',
    }))
  ) {
    return;
  }
  await run(() => closePost(props.post.id), '关闭失败');
}

async function reopen(): Promise<void> {
  await run(() => reopenPost(props.post.id), '重新打开失败');
}

async function run(action: () => Promise<PostDetail>, message: string): Promise<void> {
  if (pending.value) return;
  pending.value = true;
  error.value = '';
  try {
    emit('updated', await action());
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : message;
  } finally {
    pending.value = false;
  }
}
</script>

<template>
  <div class="status-control">
    <template v-if="post.can_manage_category">
      <span class="status-select-label">分类</span>
      <Select
        :model-value="selected"
        :disabled="pending"
        @update:model-value="(value) => applyCategory(String(value))"
      >
        <SelectTrigger aria-label="修改反馈分类" size="sm">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem v-for="option in options" :key="option.value" :value="option.value" size="sm">
            {{ option.label }}
          </SelectItem>
        </SelectContent>
      </Select>
      <IconLoader2 v-if="pending" class="spin" :size="15" :stroke-width="2" />
    </template>

    <Button
      v-if="post.can_close"
      type="button"
      :disabled="pending"
      @click="closeOwn"
      variant="outline"
      size="lg"
    >
      <IconLock :size="15" :stroke-width="2" />
      关闭（不再需要）
    </Button>

    <Button
      v-if="post.can_reopen"
      type="button"
      :disabled="pending"
      variant="outline"
      size="lg"
      @click="reopen"
    >
      <IconLockOpen :size="15" :stroke-width="2" />
      重新打开
    </Button>

    <span v-if="error" class="status-error">{{ error }}</span>
  </div>
</template>
