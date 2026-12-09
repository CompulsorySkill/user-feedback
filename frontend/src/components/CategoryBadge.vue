<script setup lang="ts">
import { computed } from 'vue';

import type { PostCategory } from '@/api/types';
import { categoryLabel } from '@/utils/category';

const props = defineProps<{ category: PostCategory | null }>();

const key = computed(() => props.category ?? 'unclassified');
const label = computed(() => categoryLabel(props.category));
</script>

<template>
  <span class="status-badge" :class="`category-${key}`">
    <span class="status-dot" />
    {{ label }}
  </span>
</template>
