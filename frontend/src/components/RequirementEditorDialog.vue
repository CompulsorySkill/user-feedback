<script setup lang="ts">
import { IconLoader2, IconRefresh } from '@tabler/icons-vue';
import { computed, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';

import { listAllPosts } from '@/api/boards';
import { ApiError } from '@/api/client';
import { getPost } from '@/api/posts';
import {
  createRequirement,
  getRequirement,
  setRequirementAssignees,
  setRequirementPosts,
  setRequirementStatus,
  updateRequirement,
} from '@/api/requirements';
import type {
  AdminUserItem,
  PostSummary,
  RequirementDetail,
  RequirementPriority,
  RequirementStatus,
} from '@/api/types';
import { listAdminUsers } from '@/api/users';
import PostEditor from '@/components/PostEditor.vue';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useConfirm } from '@/composables/useConfirm';
import type { JSONContent } from '@/types/content';
import {
  PRIORITY_ORDER,
  REQUIREMENT_PRIORITY_LABELS,
  REQUIREMENT_STATUS_LABELS,
} from '@/utils/category';

/** 新建与编辑共用：`requirementId` 为 null 是新建，`prefillPostId` 用于从反馈「提取为需求项」。 */
const props = defineProps<{
  requirementId: string | null;
  prefillPostId?: string | null;
}>();

const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ saved: [] }>();

const confirm = useConfirm();

const isNew = computed(() => props.requirementId === null);

const admins = ref<AdminUserItem[]>([]);
const linkedPosts = ref<PostSummary[]>([]);
const postQuery = ref('');
const postResults = ref<PostSummary[]>([]);

const title = ref('');
const content = ref<JSONContent | null>(null);
const priority = ref<RequirementPriority>('medium');
const status = ref<RequirementStatus>('planned');
const isPublic = ref(false);
const assigneeIds = ref<number[]>([]);

const loading = ref(false);
const saving = ref(false);
const uploading = ref(false);
const errorMessage = ref('');
const actionError = ref('');
const savingStatus = ref(false);

const canSave = computed(() => title.value.trim().length > 0 && !saving.value && !uploading.value);

const dialogTitle = computed(() => (isNew.value ? '新建需求项' : '编辑需求项'));

function adopt(item: RequirementDetail): void {
  title.value = item.title;
  content.value = item.content;
  priority.value = item.priority;
  status.value = item.status;
  isPublic.value = item.is_public;
  assigneeIds.value = item.assignees.map((a) => a.user_id);
  linkedPosts.value = item.posts.map(
    (post) =>
      ({
        id: post.post_id,
        board_slug: post.board_slug,
        board_name: post.board_name,
        title: post.title,
        excerpt: '',
        status: post.status,
        category: post.category,
        vote_count: 0,
        comment_count: 0,
        author_name: null,
        anonymous_name: null,
        is_anonymous: false,
        created_at: post.created_at,
        updated_at: post.created_at,
        tags: [],
      }) satisfies PostSummary,
  );
}

function reset(): void {
  title.value = '';
  content.value = null;
  priority.value = 'medium';
  status.value = 'planned';
  isPublic.value = false;
  assigneeIds.value = [];
  linkedPosts.value = [];
  postQuery.value = '';
  postResults.value = [];
  errorMessage.value = '';
  actionError.value = '';
}

async function load(): Promise<void> {
  if (isNew.value) {
    if (props.prefillPostId) {
      // 从反馈详情「提取为需求项」过来：预填标题并把这条反馈先挂上。
      try {
        const found = await getPost(props.prefillPostId);
        title.value = found.title;
        linkedPosts.value = [found];
      } catch {
        // 预填失败不影响手动填写。
      }
    }
    return;
  }

  loading.value = true;
  errorMessage.value = '';
  try {
    adopt(await getRequirement(String(props.requirementId)));
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载需求项失败。';
  } finally {
    loading.value = false;
  }
}

async function save(): Promise<void> {
  if (!canSave.value) return;
  saving.value = true;
  actionError.value = '';
  try {
    if (isNew.value) {
      const created = await createRequirement({
        title: title.value.trim(),
        content: content.value,
        priority: priority.value,
        is_public: isPublic.value,
        assignee_ids: assigneeIds.value,
        post_ids: linkedPosts.value.map((post) => post.id),
      });
      // 新建接口只收 planned；选了 started / completed 时补一次状态流转。
      if (status.value !== 'planned') {
        await setRequirementStatus(created.id, status.value);
      }
      emit('saved');
      open.value = false;
      return;
    }

    const id = String(props.requirementId);
    const updated = await updateRequirement(id, {
      title: title.value.trim(),
      content: content.value,
      priority: priority.value,
      is_public: isPublic.value,
    });
    // 指派与关联都是全量替换，放在主字段之后，部分失败时可重试而不会重复建项。
    await setRequirementAssignees(id, { user_ids: assigneeIds.value });
    const refreshed = await setRequirementPosts(
      id,
      linkedPosts.value.map((post) => post.id),
    );
    adopt({ ...updated, posts: refreshed.posts, assignees: refreshed.assignees });
    emit('saved');
    open.value = false;
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '保存失败，请稍后重试。';
  } finally {
    saving.value = false;
  }
}

async function changeStatus(value: unknown): Promise<void> {
  const target = String(value) as RequirementStatus;
  if (isNew.value || target === status.value) {
    status.value = target;
    return;
  }
  if (target === 'completed' && status.value === 'planned') {
    actionError.value = '必须先进入进行中，才能标记完成。';
    return;
  }
  savingStatus.value = true;
  actionError.value = '';
  try {
    adopt(await setRequirementStatus(String(props.requirementId), target));
    // 状态是即时保存的：父页面（列表 / 公开详情）要跟着刷新。
    emit('saved');
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '状态更新失败。';
  } finally {
    savingStatus.value = false;
  }
}

function toggleAssignee(userId: number): void {
  assigneeIds.value = assigneeIds.value.includes(userId)
    ? assigneeIds.value.filter((id) => id !== userId)
    : [...assigneeIds.value, userId];
}

async function searchPosts(): Promise<void> {
  actionError.value = '';
  try {
    const page = await listAllPosts({ limit: 10, q: postQuery.value.trim() || null });
    postResults.value = page.items;
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '搜索反馈失败。';
  }
}

function linkPost(post: PostSummary): void {
  if (linkedPosts.value.some((item) => item.id === post.id)) return;
  linkedPosts.value = [...linkedPosts.value, post];
  postResults.value = [];
  postQuery.value = '';
}

async function unlinkPost(postId: string): Promise<void> {
  if (!(await confirm({ title: '从这条需求项上解除该反馈的关联？' }))) return;
  linkedPosts.value = linkedPosts.value.filter((item) => item.id !== postId);
}

async function loadAdmins(): Promise<void> {
  try {
    const page = await listAdminUsers({ limit: 100 });
    admins.value = page.items.filter((user) => user.role !== 'user');
  } catch {
    // 指派名单拿不到不阻塞编辑（手动改不了指派，但标题/正文仍可保存）。
  }
}

watch(
  open,
  async (value) => {
    if (!value) return;
    reset();
    void loadAdmins();
    await load();
  },
  // 深链接（/admin/roadmap/:id 直开）挂载时 open 就是 true，不 immediate 会白屏。
  { immediate: true },
);
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-h-[85vh] overflow-y-auto sm:max-w-3xl">
      <DialogHeader>
        <DialogTitle>{{ dialogTitle }}</DialogTitle>
        <DialogDescription>
          需求项是路线图的单位：可以关联多条反馈，指派多名管理员，发布后出现在公开路线图。
        </DialogDescription>
      </DialogHeader>

      <p v-if="loading" class="loading-line">
        <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载…
      </p>

      <div v-else-if="errorMessage" class="inline-error">
        <span>{{ errorMessage }}</span>
        <Button type="button" variant="outline" size="lg" @click="load">
          <IconRefresh :size="15" :stroke-width="2" /> 重试
        </Button>
      </div>

      <form v-else class="flex flex-col gap-5" @submit.prevent="save">
        <label class="flex flex-col gap-1">
          <span class="field-label">标题</span>
          <Input v-model="title" maxlength="200" placeholder="需求项标题" required />
        </label>

        <div class="flex flex-wrap items-center gap-5">
          <label class="flex items-center gap-2 text-xs text-muted-foreground">
            状态
            <Select
              :model-value="status"
              :disabled="savingStatus"
              @update:model-value="changeStatus"
            >
              <SelectTrigger size="sm" class="min-w-[110px]" aria-label="需求项状态">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem
                  v-for="value in ['planned', 'started', 'completed'] as RequirementStatus[]"
                  :key="value"
                  :value="value"
                  size="sm"
                >
                  {{ REQUIREMENT_STATUS_LABELS[value] }}
                </SelectItem>
              </SelectContent>
            </Select>
          </label>

          <label class="flex items-center gap-2 text-xs text-muted-foreground">
            优先级
            <Select
              :model-value="priority"
              @update:model-value="(value) => (priority = String(value) as RequirementPriority)"
            >
              <SelectTrigger size="sm" class="min-w-[90px]" aria-label="需求项优先级">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="value in PRIORITY_ORDER" :key="value" :value="value" size="sm">
                  {{ REQUIREMENT_PRIORITY_LABELS[value] }}
                </SelectItem>
              </SelectContent>
            </Select>
          </label>

          <label class="flex items-center gap-2 text-xs text-muted-foreground">
            <input v-model="isPublic" type="checkbox" />
            发布到公开路线图
          </label>
        </div>

        <section class="flex flex-col gap-2">
          <span class="field-label">正文（可选）</span>
          <PostEditor
            scope="requirement"
            :initial-content="content"
            placeholder="写方案说明、验收标准…"
            aria-label="需求项正文"
            @update:json="(value) => (content = value)"
            @update:uploading="(value) => (uploading = value)"
          />
        </section>

        <section class="flex flex-col gap-2">
          <span class="field-label">指派给</span>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="user in admins"
              :key="user.id"
              type="button"
              class="rounded-full border px-3 py-1 text-xs"
              :class="
                assigneeIds.includes(user.id)
                  ? 'border-primary bg-primary/10 text-primary'
                  : 'border-border text-muted-foreground'
              "
              @click="toggleAssignee(user.id)"
            >
              {{ user.display_name || user.email }}
            </button>
          </div>
          <p v-if="!admins.length" class="text-xs text-muted-foreground">还没有可指派的管理员。</p>
        </section>

        <section class="flex flex-col gap-2">
          <span class="field-label">关联反馈</span>
          <ul v-if="linkedPosts.length" class="flex flex-col gap-1">
            <li
              v-for="post in linkedPosts"
              :key="post.id"
              class="flex items-center gap-2 rounded-md border border-border px-2 py-1.5 text-sm"
            >
              <RouterLink :to="`/post/${post.id}`" class="min-w-0 flex-1 truncate hover:underline">
                {{ post.title }}
              </RouterLink>
              <Button type="button" variant="ghost" size="sm" @click="unlinkPost(post.id)">
                移除
              </Button>
            </li>
          </ul>
          <div class="flex gap-2">
            <Input
              v-model="postQuery"
              size="sm"
              maxlength="100"
              placeholder="搜索反馈标题…"
              @keydown.enter.prevent="searchPosts"
            />
            <Button type="button" variant="outline" size="lg" @click="searchPosts">搜索</Button>
          </div>
          <ul v-if="postResults.length" class="flex flex-col gap-1">
            <li v-for="post in postResults" :key="post.id">
              <button
                type="button"
                class="w-full truncate rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                @click="linkPost(post)"
              >
                {{ post.title }}
              </button>
            </li>
          </ul>
        </section>

        <p v-if="actionError" class="inline-error">
          <span>{{ actionError }}</span>
        </p>

        <DialogFooter>
          <Button type="button" variant="ghost" size="lg" @click="open = false">取消</Button>
          <Button type="submit" size="lg" :disabled="!canSave">
            <IconLoader2 v-if="saving" class="spin" :size="15" :stroke-width="2" />
            {{ isNew ? '创建' : '保存' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
