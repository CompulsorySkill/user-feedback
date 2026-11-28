<script setup lang="ts">
import { IconInbox } from '@tabler/icons-vue';

import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from '@/components/ui/empty';

// shadcn `Empty` 的薄包装：保住既有调用点（props + 默认插槽放操作按钮），
// 空态的样式统一由 ui/empty 决定，本文件不再持有自己的 class 名。
defineProps<{
  title: string;
  description?: string;
}>();
</script>

<template>
  <Empty>
    <EmptyHeader>
      <EmptyMedia variant="icon">
        <IconInbox :size="20" :stroke-width="1.6" />
      </EmptyMedia>
      <EmptyTitle>{{ title }}</EmptyTitle>
      <EmptyDescription v-if="description">{{ description }}</EmptyDescription>
    </EmptyHeader>
    <slot />
  </Empty>
</template>
