<script setup lang="ts">
import { IconLoader2, IconRefresh, IconSearch, IconShieldUp } from '@tabler/icons-vue';
import { onMounted, ref } from 'vue';

import { ApiError } from '@/api/client';
import type { AdminUserItem } from '@/api/types';
import { listAdminUsers, updateAdminUserRole, type EffectiveRole } from '@/api/users';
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
import { useAuthStore } from '@/stores/auth';
import { formatDateTime } from '@/utils/date';

const PAGE_SIZE = 30;

const auth = useAuthStore();
const confirm = useConfirm();

const users = ref<AdminUserItem[]>([]);
const nextCursor = ref<number | null>(null);
const loading = ref(true);
const loadingMore = ref(false);
const errorMessage = ref('');
const actionError = ref('');
const changingId = ref<number | null>(null);
const searchInput = ref('');
const searchQuery = ref('');
const roleFilter = ref<'all' | EffectiveRole>('all');

function onRoleChange(value: unknown): void {
  roleFilter.value = String(value ?? 'all') as 'all' | EffectiveRole;
  void load();
}

async function load(): Promise<void> {
  searchQuery.value = searchInput.value.trim();
  loading.value = true;
  errorMessage.value = '';
  actionError.value = '';
  try {
    const page = await listAdminUsers({
      limit: PAGE_SIZE,
      q: searchQuery.value || null,
      role: roleFilter.value === 'all' ? null : roleFilter.value,
    });
    users.value = page.items;
    nextCursor.value = page.next_cursor ? Number(page.next_cursor) : null;
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载用户目录失败。';
  } finally {
    loading.value = false;
  }
}

async function loadMore(): Promise<void> {
  if (!nextCursor.value || loadingMore.value) return;
  loadingMore.value = true;
  try {
    const page = await listAdminUsers({
      limit: PAGE_SIZE,
      before_id: nextCursor.value,
      q: searchQuery.value || null,
      role: roleFilter.value === 'all' ? null : roleFilter.value,
    });
    const seen = new Set(users.value.map((item) => item.id));
    users.value = [...users.value, ...page.items.filter((item) => !seen.has(item.id))];
    nextCursor.value = page.next_cursor ? Number(page.next_cursor) : null;
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载更多失败。';
  } finally {
    loadingMore.value = false;
  }
}

async function reset(): Promise<void> {
  searchInput.value = '';
  roleFilter.value = 'all';
  await load();
}

/** 提升 / 降级管理员：只有系统管理员看得到入口，权限仍在服务端校验。 */
async function changeRole(user: AdminUserItem, target: 'user' | 'admin'): Promise<void> {
  if (changingId.value !== null) return;
  const promoting = target === 'admin';
  const ok = await confirm({
    title: promoting ? `将 ${user.email} 提升为管理员？` : `将 ${user.email} 降级为普通用户？`,
    message: promoting
      ? '该用户将获得看板、标签、公告、更新日志与状态流转等全部管理权限。'
      : '该用户将失去全部管理权限，其已发布的反馈与评论不受影响。',
    confirmText: promoting ? '提升为管理员' : '降级为普通用户',
    danger: !promoting,
  });
  if (!ok) return;

  changingId.value = user.id;
  actionError.value = '';
  try {
    const updated = await updateAdminUserRole(user.id, target);
    users.value = users.value.map((item) => (item.id === updated.id ? updated : item));
  } catch (error) {
    if (error instanceof ApiError && error.code === 'CANNOT_CHANGE_SYSTEM_ADMIN') {
      actionError.value = '系统管理员由 ADMIN_EMAILS 指定，界面不可更改。';
    } else if (error instanceof ApiError && error.code === 'USER_NOT_FOUND') {
      actionError.value = '该用户已不存在，请重新加载列表。';
    } else if (error instanceof ApiError && error.code === 'SYSTEM_ADMIN_REQUIRED') {
      actionError.value = '只有系统管理员可以调整角色。';
    } else {
      actionError.value = error instanceof ApiError ? error.message : '调整角色失败，请稍后重试。';
    }
  } finally {
    changingId.value = null;
  }
}

onMounted(load);
</script>

<template>
  <div class="container">
    <header class="page-header">
      <p class="eyebrow">Admin</p>
      <h1>用户管理</h1>
      <p class="hero-lead">
        这里只列出登录过的账号（SSO 首次登录时自动创建）。系统管理员由环境变量 ADMIN_EMAILS
        指定、界面不可更改；管理员由系统管理员在本页提升或降级。
      </p>
    </header>

    <form class="admin-toolbar" @submit.prevent="load">
      <label class="admin-filter">
        <span class="field-label">搜索</span>
        <Input
          v-model="searchInput"
          size="sm"
          type="search"
          maxlength="100"
          placeholder="邮箱或显示名"
        />
      </label>
      <label class="admin-filter">
        <span class="field-label">角色</span>
        <Select :model-value="roleFilter" @update:model-value="onRoleChange">
          <SelectTrigger size="sm" class="min-w-[200px]" aria-label="按角色筛选">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" size="sm">全部角色</SelectItem>
            <SelectItem value="system_admin" size="sm">系统管理员</SelectItem>
            <SelectItem value="admin" size="sm">管理员</SelectItem>
            <SelectItem value="user" size="sm">普通用户</SelectItem>
          </SelectContent>
        </Select>
      </label>
      <Button type="submit" variant="default" size="lg">
        <IconSearch :size="16" :stroke-width="2" /> 搜索
      </Button>
      <Button type="button" @click="reset" variant="outline" size="lg">
        <IconRefresh :size="14" :stroke-width="2" /> 重置
      </Button>
    </form>

    <p v-if="!auth.isSystemAdmin" class="muted admin-role-hint">
      仅系统管理员（由 ADMIN_EMAILS 指定）可以调整他人角色，本页对你只读。
    </p>

    <div v-if="actionError" class="inline-error">
      <span>{{ actionError }}</span>
    </div>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在加载用户…
    </p>

    <div v-else-if="errorMessage" class="inline-error">
      <span>{{ errorMessage }}</span>
      <Button type="button" @click="load" variant="outline" size="lg">
        <IconRefresh :size="15" :stroke-width="2" /> 重试
      </Button>
    </div>

    <div v-else class="admin-list">
      <div v-for="user in users" :key="user.id" class="admin-item">
        <div class="admin-item-main">
          <span class="admin-item-title">{{ user.email }}</span>
          <span v-if="user.display_name" class="admin-item-sub">{{ user.display_name }}</span>
          <span v-if="user.role === 'system_admin'" class="admin-badge">SYSTEM ADMIN</span>
          <span v-else-if="user.role === 'admin'" class="admin-badge">ADMIN</span>
        </div>
        <span class="admin-item-count">
          {{ user.post_count }} 反馈 · {{ user.comment_count }} 评论
        </span>
        <time class="admin-item-count">{{ formatDateTime(user.created_at) }}</time>

        <span
          v-if="user.role === 'system_admin'"
          class="admin-item-count"
          title="系统管理员由 ADMIN_EMAILS 指定，界面不可更改"
        >
          由环境变量指定
        </span>
        <Button
          v-else-if="auth.isSystemAdmin && user.role === 'user'"
          type="button"
          variant="outline"
          size="sm"
          :disabled="changingId === user.id"
          @click="changeRole(user, 'admin')"
        >
          <IconLoader2 v-if="changingId === user.id" class="spin" :size="14" :stroke-width="2" />
          <IconShieldUp v-else :size="14" :stroke-width="2" />
          提升为管理员
        </Button>
        <Button
          v-else-if="auth.isSystemAdmin && user.role === 'admin'"
          type="button"
          variant="ghost"
          size="sm"
          :disabled="changingId === user.id"
          @click="changeRole(user, 'user')"
        >
          <IconLoader2 v-if="changingId === user.id" class="spin" :size="14" :stroke-width="2" />
          降级为普通用户
        </Button>
      </div>

      <Empty v-if="users.length === 0" data-empty-users>
        <EmptyHeader>
          <EmptyTitle>
            {{ searchQuery ? `没有找到匹配「${searchQuery}」的用户。` : '还没有登录过的用户。' }}
          </EmptyTitle>
        </EmptyHeader>
      </Empty>

      <div v-if="nextCursor" class="load-more">
        <Button type="button" :disabled="loadingMore" @click="loadMore" variant="ghost" size="lg">
          <IconLoader2 v-if="loadingMore" class="spin" :size="16" :stroke-width="2" />
          {{ loadingMore ? '加载中…' : '加载更多' }}
        </Button>
      </div>
    </div>
  </div>
</template>
