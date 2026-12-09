<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink, RouterView, useRoute } from 'vue-router';

import { buttonVariants } from '@/components/ui/button';

// 分区的顺序按「内容 → 人 → 需求」排：看板是反馈的容器，标签与用户是维护项，
// 路线图跨看板生效。
const TABS = [
  { to: '/admin/boards', label: '看板' },
  { to: '/admin/tags', label: '标签' },
  { to: '/admin/users', label: '用户' },
  { to: '/admin/roadmap', label: '路线图' },
] as const;

const route = useRoute();
const path = computed(() => route.path);

// 路线图的新建 / 编辑页也属于「路线图」分区，所以用前缀匹配而不是精确匹配。
function isActive(to: string): boolean {
  return path.value === to || path.value.startsWith(`${to}/`);
}
</script>

<template>
  <div>
    <div class="container">
      <header class="page-header flex flex-wrap items-center justify-between gap-3">
        <h1>管理</h1>
        <nav class="flex items-center gap-1" aria-label="管理分区">
          <RouterLink
            v-for="tab in TABS"
            :key="tab.to"
            :to="tab.to"
            data-slot="button"
            :aria-current="isActive(tab.to) ? 'page' : undefined"
            :class="buttonVariants({ variant: isActive(tab.to) ? 'default' : 'ghost', size: 'sm' })"
          >
            {{ tab.label }}
          </RouterLink>
        </nav>
      </header>
    </div>

    <RouterView />
  </div>
</template>
