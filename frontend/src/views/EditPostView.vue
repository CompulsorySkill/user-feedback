<script setup lang="ts">
import { IconArrowLeft, IconLoader2, IconSend } from '@tabler/icons-vue';
import { computed, onMounted, ref } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';

import { listBoards } from '@/api/boards';
import { ApiError } from '@/api/client';
import { updatePost } from '@/api/postActions';
import { getPost } from '@/api/posts';
import { listBuiltinTags } from '@/api/tags';
import type { Board, PostDetail, TagSummary } from '@/api/types';
import PostEditor from '@/components/PostEditor.vue';
import TagPicker from '@/components/TagPicker.vue';
import { Button, buttonVariants } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useAuthStore } from '@/stores/auth';
import type { JSONContent } from '@/types/content';

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

const post = ref<PostDetail | null>(null);
const loading = ref(true);
const loadError = ref('');
const title = ref('');
const contact = ref('');
const tags = ref<string[]>([]);
const tagSuggestions = ref<TagSummary[]>([]);
const boards = ref<Board[]>([]);
const boardSlug = ref('');
// 当前看板可能已转为非公开（不在 /v1/boards 里），仍需作为选项显示当前值。
const boardOptions = computed(() => {
  const options = boards.value.map((item) => ({ slug: item.slug, name: item.name }));
  const current = post.value?.board;
  if (current && !options.some((item) => item.slug === current.slug)) {
    options.unshift({ slug: current.slug, name: current.name });
  }
  return options;
});
const editorRef = ref<InstanceType<typeof PostEditor> | null>(null);
const submitting = ref(false);
const error = ref('');

const canEdit = computed(() => post.value?.can_edit ?? false);
// 匿名发布的反馈不能迁移看板，服务端会回 403 POST_BOARD_MOVE_FORBIDDEN。
const canMoveBoard = computed(
  () => Boolean(post.value) && (auth.isAdmin || !post.value?.is_anonymous),
);

async function load(): Promise<void> {
  loading.value = true;
  loadError.value = '';
  try {
    if (!auth.me) await auth.hydrate();
    post.value = await getPost(String(route.params.id ?? ''));
    title.value = post.value.title;
    // 联系方式只对作者与管理员返回，非作者进来时就是空值。
    contact.value = post.value.contact ?? '';
    tags.value = post.value.tags.map((tag) => tag.name);
    boardSlug.value = post.value.board.slug;
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : '加载失败';
  } finally {
    loading.value = false;
  }
}

async function loadTags(): Promise<void> {
  try {
    tagSuggestions.value = await listBuiltinTags();
  } catch {
    tagSuggestions.value = [];
  }
}

async function loadBoards(): Promise<void> {
  try {
    boards.value = await listBoards();
  } catch {
    boards.value = [];
  }
}

async function submit(): Promise<void> {
  if (!post.value || submitting.value) return;
  const trimmedTitle = title.value.trim();
  if (!trimmedTitle) {
    error.value = '请填写标题';
    return;
  }
  const content = editorRef.value?.getJSON() as JSONContent | null;
  if (!content || editorRef.value?.isEmpty()) {
    error.value = '请填写正文';
    return;
  }

  submitting.value = true;
  error.value = '';
  try {
    const input: Parameters<typeof updatePost>[1] = {
      title: trimmedTitle,
      content,
      tags: tags.value,
      // 总是提交，空串即清空（接口约定：不传 = 不改）。
      contact: contact.value.trim(),
    };
    // 只在不同时提交，避免当前看板已转私有被服务端拒绝。
    if (boardSlug.value && boardSlug.value !== post.value.board.slug) {
      input.board_slug = boardSlug.value;
    }
    await updatePost(post.value.id, input);
    await router.push(`/post/${post.value.id}`);
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '保存失败，请重试';
  } finally {
    submitting.value = false;
  }
}

onMounted(() => {
  void load();
  void loadTags();
  void loadBoards();
});
</script>

<template>
  <div class="container">
    <RouterLink :to="post ? `/post/${post.id}` : '/'" class="back-link">
      <IconArrowLeft :size="15" :stroke-width="2" /> 返回反馈
    </RouterLink>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载…
    </p>
    <div v-else-if="loadError" class="inline-error">{{ loadError }}</div>

    <template v-else-if="post">
      <header class="page-header">
        <p class="eyebrow">编辑反馈</p>
        <h1>编辑反馈</h1>
        <p class="muted">
          编辑即覆盖，不保留历史版本；每次保存都会在进度时间线留一条记录，已关闭的反馈仅管理员可编辑。
        </p>
      </header>

      <div v-if="!canEdit" class="notice notice-closed">
        你没有编辑这条反馈的权限（不是作者，或反馈已关闭）。
      </div>

      <form v-else class="compose" @submit.prevent="submit">
        <label class="field">
          <span class="field-label">标题</span>
          <Input v-model="title" maxlength="200" />
        </label>

        <div class="field">
          <span class="field-label">所属板块</span>
          <Select
            :model-value="boardSlug"
            :disabled="!canMoveBoard"
            @update:model-value="(value) => (boardSlug = String(value))"
          >
            <SelectTrigger class="w-full" aria-label="选择所属板块">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="item in boardOptions" :key="item.slug" :value="item.slug">
                {{ item.name }}
              </SelectItem>
            </SelectContent>
          </Select>
          <span v-if="!canMoveBoard" class="muted">
            匿名发布的反馈不能迁移看板，登录后即可调整。
          </span>
        </div>

        <div class="field">
          <span class="field-label">标签（最多 5 个）</span>
          <TagPicker v-model="tags" :suggestions="tagSuggestions" />
        </div>

        <div class="field">
          <span class="field-label">正文</span>
          <PostEditor
            ref="editorRef"
            :initial-content="post.content"
            placeholder="描述你的建议、复现步骤或期望结果…支持直接粘贴图片、插入视频"
          />
        </div>

        <div class="field">
          <span class="field-label">联系方式（可选）</span>
          <Input
            v-model="contact"
            type="text"
            maxlength="200"
            placeholder="办公电话、联系人等，只有管理员能看到"
          />
        </div>

        <p v-if="error" class="inline-error">{{ error }}</p>

        <div class="compose-actions">
          <span class="muted">当前状态：{{ post.status }}</span>
          <div class="compose-buttons">
            <RouterLink
              :to="`/post/${post.id}`"
              data-slot="button"
              :class="buttonVariants({ variant: 'ghost', size: 'lg' })"
              >取消</RouterLink
            >
            <Button type="submit" :disabled="submitting" variant="default" size="lg">
              <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
              <IconSend v-else :size="16" :stroke-width="2" />
              保存修改
            </Button>
          </div>
        </div>
      </form>
    </template>
  </div>
</template>
