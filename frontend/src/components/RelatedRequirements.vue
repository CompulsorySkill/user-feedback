<script setup lang="ts">
import { IconLink, IconLoader2, IconPlus } from '@tabler/icons-vue';
import { computed, ref } from 'vue';
import { RouterLink } from 'vue-router';

import { ApiError } from '@/api/client';
import {
  createRequirement,
  getRequirement,
  listRequirements,
  setRequirementPosts,
} from '@/api/requirements';
import type { PostDetail, RequirementPriority, RequirementSummary } from '@/api/types';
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
import { REQUIREMENT_PRIORITY_LABELS, REQUIREMENT_STATUS_LABELS } from '@/utils/category';

const props = defineProps<{ post: PostDetail }>();
const emit = defineEmits<{ updated: [post: PostDetail] }>();

const creating = ref(false);
const createOpen = ref(false);
const createTitle = ref('');
const createPriority = ref<RequirementPriority>('medium');
const createPublic = ref(false);

const linking = ref(false);
const linkOpen = ref(false);
const linkQuery = ref('');
const linkResults = ref<RequirementSummary[]>([]);
const linkSelected = ref<RequirementSummary | null>(null);
const linkError = ref('');
const error = ref('');

/** 已公开的项对所有人可见；未公开的只有管理员能在管理端打开。 */
function targetFor(item: { id: string; is_public: boolean }): string {
  return item.is_public ? `/roadmap/${item.id}` : `/admin/roadmap/${item.id}`;
}

const canManage = computed(() => props.post.can_manage_requirements);

function openCreate(): void {
  createTitle.value = props.post.title;
  createPriority.value = 'medium';
  createPublic.value = false;
  error.value = '';
  createOpen.value = true;
}

async function submitCreate(): Promise<void> {
  if (creating.value) return;
  creating.value = true;
  error.value = '';
  try {
    await createRequirement({
      title: createTitle.value.trim(),
      priority: createPriority.value,
      is_public: createPublic.value,
      post_ids: [props.post.id],
    });
    createOpen.value = false;
    emit('updated', props.post);
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '提取需求项失败';
  } finally {
    creating.value = false;
  }
}

function openLink(): void {
  linkQuery.value = '';
  linkResults.value = [];
  linkSelected.value = null;
  linkError.value = '';
  linkOpen.value = true;
  void search();
}

async function search(): Promise<void> {
  linkError.value = '';
  try {
    const page = await listRequirements({ q: linkQuery.value || null, limit: 10 });
    linkResults.value = page.items;
  } catch (err) {
    linkError.value = err instanceof ApiError ? err.message : '搜索失败';
  }
}

async function submitLink(): Promise<void> {
  if (linking.value || !linkSelected.value) return;
  linking.value = true;
  linkError.value = '';
  try {
    // PUT 是全量替换：先取该项现有的关联，再把当前反馈并进去。
    const detail = await getRequirement(linkSelected.value.id);
    const ids = new Set(detail.posts.map((item) => item.post_id));
    ids.add(props.post.id);
    await setRequirementPosts(linkSelected.value.id, [...ids]);
    linkOpen.value = false;
    emit('updated', props.post);
  } catch (err) {
    linkError.value = err instanceof ApiError ? err.message : '关联失败';
  } finally {
    linking.value = false;
  }
}
</script>

<template>
  <section
    class="rounded-lg border border-border bg-card p-4"
    aria-labelledby="post-requirements-title"
  >
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h2 id="post-requirements-title" class="text-sm font-semibold text-foreground">相关需求项</h2>
      <div v-if="canManage" class="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="lg" @click="openCreate">
          <IconPlus :size="14" :stroke-width="2" /> 提取为需求项
        </Button>
        <Button type="button" variant="ghost" size="lg" @click="openLink">
          <IconLink :size="14" :stroke-width="2" /> 关联已有项
        </Button>
      </div>
    </div>

    <ul v-if="post.requirements.length" class="mt-3 flex flex-col gap-1.5">
      <li v-for="item in post.requirements" :key="item.id">
        <RouterLink
          :to="targetFor(item)"
          class="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md px-2 py-1.5 text-sm hover:bg-accent"
        >
          <span class="font-medium text-foreground">{{ item.title }}</span>
          <span class="text-xs text-muted-foreground">
            {{ REQUIREMENT_STATUS_LABELS[item.status] }} · 优先级
            {{ REQUIREMENT_PRIORITY_LABELS[item.priority] }}
          </span>
          <span v-if="!item.is_public" class="text-xs text-muted-foreground">（未公开）</span>
        </RouterLink>
      </li>
    </ul>
    <p v-else class="mt-3 text-xs text-muted-foreground">
      {{ canManage ? '还没有关联的需求项，可以从这条反馈提取。' : '还没有公开的相关需求项。' }}
    </p>

    <p v-if="error" class="mt-3 text-xs text-destructive">{{ error }}</p>

    <Dialog v-model:open="createOpen">
      <DialogContent class="max-w-md">
        <DialogHeader>
          <DialogTitle>提取为需求项</DialogTitle>
          <DialogDescription>
            会用这条反馈的标题作为需求项标题，并自动建立关联。
          </DialogDescription>
        </DialogHeader>
        <div class="flex flex-col gap-3">
          <label class="flex flex-col gap-1">
            <span class="text-xs text-muted-foreground">标题</span>
            <Input v-model="createTitle" maxlength="200" placeholder="需求项标题" />
          </label>
          <div class="flex flex-wrap items-center gap-4">
            <label class="flex items-center gap-2 text-xs text-muted-foreground">
              优先级
              <Select
                :model-value="createPriority"
                @update:model-value="
                  (value) => (createPriority = String(value) as RequirementPriority)
                "
              >
                <SelectTrigger size="sm" class="min-w-[90px]" aria-label="选择优先级">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="high" size="sm">高</SelectItem>
                  <SelectItem value="medium" size="sm">中</SelectItem>
                  <SelectItem value="low" size="sm">低</SelectItem>
                </SelectContent>
              </Select>
            </label>
            <label class="flex items-center gap-2 text-xs text-muted-foreground">
              <input v-model="createPublic" type="checkbox" />
              发布到公开路线图
            </label>
          </div>
        </div>
        <DialogFooter>
          <Button type="button" variant="ghost" size="lg" @click="createOpen = false">
            取消
          </Button>
          <Button
            type="button"
            size="lg"
            :disabled="creating || !createTitle.trim()"
            @click="submitCreate"
          >
            <IconLoader2 v-if="creating" class="spin" :size="15" :stroke-width="2" />
            创建并关联
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog v-model:open="linkOpen">
      <DialogContent class="max-w-lg">
        <DialogHeader>
          <DialogTitle>关联已有需求项</DialogTitle>
          <DialogDescription>按标题搜索，把这条反馈并入选中的需求项。</DialogDescription>
        </DialogHeader>
        <div class="flex gap-2">
          <Input
            v-model="linkQuery"
            size="sm"
            maxlength="100"
            placeholder="搜索需求项标题…"
            @keydown.enter.prevent="search"
          />
          <Button type="button" variant="outline" size="lg" @click="search">搜索</Button>
        </div>
        <ul class="mt-2 max-h-64 overflow-y-auto">
          <li v-for="item in linkResults" :key="item.id">
            <button
              type="button"
              class="flex w-full flex-wrap items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
              :class="linkSelected?.id === item.id ? 'bg-accent' : ''"
              @click="linkSelected = item"
            >
              <span class="font-medium text-foreground">{{ item.title }}</span>
              <span class="text-xs text-muted-foreground">
                {{ REQUIREMENT_STATUS_LABELS[item.status] }} · {{ item.post_count }} 条反馈
              </span>
            </button>
          </li>
        </ul>
        <p v-if="!linkResults.length" class="mt-2 text-xs text-muted-foreground">
          没有匹配的需求项。
        </p>
        <p v-if="linkError" class="mt-2 text-xs text-destructive">{{ linkError }}</p>
        <DialogFooter>
          <Button type="button" variant="ghost" size="lg" @click="linkOpen = false">取消</Button>
          <Button type="button" size="lg" :disabled="linking || !linkSelected" @click="submitLink">
            <IconLoader2 v-if="linking" class="spin" :size="15" :stroke-width="2" />
            关联这条反馈
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </section>
</template>
