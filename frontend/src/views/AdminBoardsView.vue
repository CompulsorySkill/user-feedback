<script setup lang="ts">
import {
  IconDeviceFloppy,
  IconLoader2,
  IconPencil,
  IconPlus,
  IconRefresh,
  IconTrash,
  IconX,
} from '@tabler/icons-vue';
import { onMounted, ref } from 'vue';

import { createBoard, deleteBoard, listAdminBoards, updateBoard } from '@/api/boards';
import { ApiError } from '@/api/client';
import type { Board, BoardCapability, BoardPermissions, BoardRole } from '@/api/types';
import { Button } from '@/components/ui/button';
import { Empty, EmptyHeader, EmptyTitle } from '@/components/ui/empty';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useConfirm } from '@/composables/useConfirm';

const confirm = useConfirm();

interface BoardForm {
  slug: string;
  name: string;
  description: string;
  permissions: BoardPermissions;
}

const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])$/;

const CAPABILITIES: { key: BoardCapability; label: string }[] = [
  { key: 'view', label: '可查看' },
  { key: 'act', label: '参与' },
];

// 角色是单调阶梯：选了「谁都能」，登录用户与管理员自然也能。
const ROLE_OPTIONS: { value: BoardRole; label: string }[] = [
  { value: 'anonymous', label: '谁都能' },
  { value: 'user', label: '仅登录用户' },
  { value: 'admin', label: '仅管理员' },
];

const ROLE_LABEL: Record<BoardRole, string> = {
  anonymous: '谁都能',
  user: '仅登录用户',
  admin: '仅管理员',
};

function emptyForm(): BoardForm {
  return {
    slug: '',
    name: '',
    description: '',
    permissions: { view: 'anonymous', act: 'anonymous' },
  };
}

const boards = ref<Board[]>([]);
const loading = ref(true);
const errorMessage = ref('');
const actionError = ref('');

const formOpen = ref(false);
const editingId = ref<number | null>(null);
const form = ref<BoardForm>(emptyForm());
const saving = ref(false);
const deletingId = ref<number | null>(null);

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = '';
  try {
    boards.value = await listAdminBoards();
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载看板失败，请稍后重试。';
  } finally {
    loading.value = false;
  }
}

function openCreate(): void {
  editingId.value = null;
  form.value = emptyForm();
  formOpen.value = true;
  actionError.value = '';
}

function openEdit(board: Board): void {
  editingId.value = board.id;
  form.value = {
    slug: board.slug,
    name: board.name,
    description: board.description ?? '',
    permissions: { ...board.permissions },
  };
  formOpen.value = true;
  actionError.value = '';
}

function closeForm(): void {
  formOpen.value = false;
  editingId.value = null;
  actionError.value = '';
}

async function save(): Promise<void> {
  if (saving.value) return;
  actionError.value = '';
  const slug = form.value.slug.trim().toLowerCase();
  const name = form.value.name.trim();
  if (!SLUG_RE.test(slug) || slug.length < 2) {
    actionError.value = '标识需为 2–64 位小写字母、数字或中划线，且不能以中划线开头或结尾。';
    return;
  }
  if (!name) {
    actionError.value = '请填写看板名称。';
    return;
  }

  saving.value = true;
  const payload = {
    slug,
    name,
    description: form.value.description.trim() || null,
    permissions: form.value.permissions,
  };
  try {
    if (editingId.value === null) {
      await createBoard(payload);
    } else {
      await updateBoard(editingId.value, payload);
    }
    closeForm();
    await load();
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '保存失败，请稍后重试。';
  } finally {
    saving.value = false;
  }
}

async function remove(board: Board): Promise<void> {
  if (deletingId.value !== null) return;
  const warning =
    board.post_count > 0
      ? `看板「${board.name}」下有 ${board.post_count} 条反馈，删除会一并清理这些反馈、评论与投票，且不可撤销。确认删除？`
      : `确认删除看板「${board.name}」？此操作不可撤销。`;
  if (!(await confirm({ title: warning }))) return;
  deletingId.value = board.id;
  actionError.value = '';
  try {
    await deleteBoard(board.id, board.post_count > 0);
    if (editingId.value === board.id) closeForm();
    await load();
  } catch (error) {
    actionError.value = error instanceof ApiError ? error.message : '删除失败，请稍后重试。';
  } finally {
    deletingId.value = null;
  }
}

onMounted(load);
</script>

<template>
  <div class="container">
    <header class="page-header page-header-row">
      <div>
        <p class="eyebrow">Admin</p>
        <h1>看板管理</h1>
        <p class="hero-lead">新增、编辑或删除看板；删除看板会连带清理其反馈、评论与投票。</p>
      </div>
      <Button type="button" @click="openCreate" variant="default" size="lg">
        <IconPlus :size="16" :stroke-width="2" />
        新建看板
      </Button>
    </header>

    <div v-if="actionError" class="inline-error admin-action-error">
      {{ actionError }}
    </div>

    <form v-if="formOpen" class="compose board-admin-form" @submit.prevent="save">
      <div class="board-admin-form-head">
        <h2>{{ editingId === null ? '新建看板' : '编辑看板' }}</h2>
        <button type="button" class="form-close" aria-label="关闭表单" @click="closeForm">
          <IconX :size="15" :stroke-width="2" />
        </button>
      </div>

      <div class="board-admin-fields">
        <label class="field">
          <span class="field-label">标识（slug）</span>
          <Input v-model="form.slug" maxlength="64" placeholder="product" autocomplete="off" />
          <span class="board-admin-hint">用于地址 /b/&lt;slug&gt;，仅小写字母、数字与中划线。</span>
        </label>

        <label class="field">
          <span class="field-label">名称</span>
          <Input v-model="form.name" maxlength="128" placeholder="功能建议" />
        </label>
      </div>

      <label class="field">
        <span class="field-label">描述</span>
        <textarea
          v-model="form.description"
          class="field-textarea"
          maxlength="500"
          rows="2"
          placeholder="这个看板收集什么类型的反馈？"
        />
      </label>

      <div class="flex flex-col gap-3 rounded-lg border border-border px-3 py-3">
        <div
          v-for="capability in CAPABILITIES"
          :key="capability.key"
          class="flex items-center justify-between gap-3"
        >
          <span class="text-muted-foreground">{{ capability.label }}</span>
          <Select
            :model-value="form.permissions[capability.key]"
            @update:model-value="(value) => (form.permissions[capability.key] = value as BoardRole)"
          >
            <SelectTrigger size="sm" class="w-36" :aria-label="`${capability.label}权限`">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem
                v-for="option in ROLE_OPTIONS"
                :key="option.value"
                :value="option.value"
                size="sm"
              >
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
        </div>
        <p class="text-xs text-muted-foreground">
          角色是单调阶梯：谁都能做 ⇒ 登录用户也能做 ⇒ 管理员恒可。「参与」= 发布反馈 + 投票 + 评论；
          不可查看的看板也无法参与，因此「参与」不能比「可查看」更宽松。
        </p>
      </div>

      <div class="compose-actions">
        <span class="board-admin-hint"
          >所有看板都对所有人可见，这里的开关只约束新增的发布 / 投票 / 评论。</span
        >
        <div class="compose-buttons">
          <Button type="button" @click="closeForm" variant="ghost" size="lg">取消</Button>
          <Button type="submit" :disabled="saving" variant="default" size="lg">
            <IconLoader2 v-if="saving" class="spin" :size="16" :stroke-width="2" />
            <IconDeviceFloppy v-else :size="16" :stroke-width="2" />
            保存
          </Button>
        </div>
      </div>
    </form>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载看板…
    </p>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" @click="load" variant="ghost" size="lg">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <div v-else class="board-admin-list">
      <article v-for="board in boards" :key="board.id" class="board-admin-item">
        <div class="board-admin-main">
          <div class="board-admin-title">
            <h2>{{ board.name }}</h2>
            <span class="board-slug">/{{ board.slug }}</span>
          </div>
          <p class="board-admin-desc">{{ board.description ?? '暂无描述' }}</p>
          <div class="board-admin-meta">
            <span>{{ board.post_count }} 条反馈</span>
            <span v-for="capability in CAPABILITIES" :key="capability.key">
              {{ capability.label }}：{{ ROLE_LABEL[board.permissions[capability.key]] }}
            </span>
          </div>
        </div>
        <div class="board-admin-actions">
          <Button type="button" @click="openEdit(board)" variant="ghost" size="lg">
            <IconPencil :size="14" :stroke-width="2" /> 编辑
          </Button>
          <Button
            type="button"
            :disabled="deletingId !== null"
            :title="board.post_count > 0 ? '删除看板并级联清理其反馈' : '删除看板'"
            @click="remove(board)"
            variant="destructive"
            size="lg"
          >
            <IconLoader2 v-if="deletingId === board.id" class="spin" :size="14" :stroke-width="2" />
            <IconTrash v-else :size="14" :stroke-width="2" />
            删除
          </Button>
        </div>
      </article>

      <Empty v-if="boards.length === 0" data-empty-boards>
        <EmptyHeader>
          <EmptyTitle>还没有看板，点击右上角「新建看板」开始。</EmptyTitle>
        </EmptyHeader>
      </Empty>
    </div>
  </div>
</template>
