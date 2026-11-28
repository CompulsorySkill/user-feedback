<script setup lang="ts">
import { IconArrowLeft, IconLoader2, IconLogin } from '@tabler/icons-vue';
import { computed, onMounted, ref } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';

import {
  adminLogin,
  devLogin,
  getAuthCapabilities,
  ssoLogin,
  type AuthCapabilities,
} from '@/api/auth';
import { ApiError } from '@/api/client';
import { Button, buttonVariants } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useAuthStore } from '@/stores/auth';

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

const caps = ref<AuthCapabilities | null>(null);
const loading = ref(true);
const submitting = ref(false);
const error = ref('');

const token = ref('');
const email = ref('admin@example.com');
const name = ref('管理员');
const adminEmail = ref('');
const adminPassword = ref('');
const adminName = ref('');

/** SSO 不可用时直接把默认页签落到可用的登录方式上。 */
const activeTab = ref<'sso' | 'admin' | 'dev'>('sso');

const redirectTo = computed(() => {
  const raw = route.query.redirect;
  if (typeof raw !== 'string' || !raw.startsWith('/') || raw.startsWith('//')) return '/';
  return raw;
});

async function load(): Promise<void> {
  loading.value = true;
  try {
    const capabilities = await getAuthCapabilities();
    caps.value = capabilities;
    if (!capabilities.sso) {
      activeTab.value = capabilities.admin_login ? 'admin' : capabilities.dev_login ? 'dev' : 'sso';
    }
    if (!auth.me) await auth.hydrate();
  } finally {
    loading.value = false;
  }
}

async function loginWithSso(): Promise<void> {
  if (!token.value.trim()) {
    error.value = '请粘贴 SSO token';
    return;
  }
  if (submitting.value) return;
  submitting.value = true;
  error.value = '';
  try {
    // POST 提交 token，由后端下发 HttpOnly 会话；token 不进入 URL / 历史记录。
    const result = await ssoLogin(token.value.trim(), redirectTo.value);
    await auth.hydrate();
    await router.replace(result.redirect_to);
  } catch (err) {
    error.value =
      err instanceof ApiError
        ? err.status === 401
          ? 'SSO token 无效或已过期'
          : err.message
        : 'SSO 登录失败';
  } finally {
    submitting.value = false;
  }
}

function adminLoginError(err: unknown): string {
  if (!(err instanceof ApiError)) return '管理员登录失败';
  if (err.status === 401) return '管理员邮箱或密码不正确';
  if (err.status === 404) return '未配置 ADMIN_EMAILS / ADMIN_PASSWORD，密码登录不可用';
  return err.message;
}

async function loginAsAdmin(): Promise<void> {
  if (!adminEmail.value.trim() || !adminPassword.value || submitting.value) return;
  submitting.value = true;
  error.value = '';
  try {
    await adminLogin(
      adminEmail.value.trim(),
      adminPassword.value,
      adminName.value.trim() || undefined,
    );
    await auth.hydrate();
    await router.replace(redirectTo.value);
  } catch (err) {
    error.value = adminLoginError(err);
  } finally {
    submitting.value = false;
  }
}

async function loginAsDev(): Promise<void> {
  if (!email.value.trim() || submitting.value) return;
  submitting.value = true;
  error.value = '';
  try {
    await devLogin(email.value.trim(), name.value.trim() || undefined);
    await auth.hydrate();
    await router.replace(redirectTo.value);
  } catch (err) {
    error.value =
      err instanceof ApiError
        ? err.status === 404
          ? '当前环境未开启快速登录，请走 SSO'
          : err.message
        : '登录失败';
  } finally {
    submitting.value = false;
  }
}

onMounted(load);
</script>

<template>
  <div class="container">
    <RouterLink to="/b" class="back-link">
      <IconArrowLeft :size="15" :stroke-width="2" /> 返回全部反馈
    </RouterLink>

    <div class="mx-auto w-full max-w-md rounded-lg border border-border bg-card p-6 shadow-sm">
      <p v-if="loading" class="loading-line">
        <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在检查登录能力…
      </p>

      <template v-else-if="auth.isAuthenticated">
        <h1 class="text-base font-semibold">已登录</h1>
        <p class="mt-2 text-xs text-muted-foreground">
          当前账号
          <strong class="font-semibold text-foreground">{{ auth.displayName }}</strong>
          <span v-if="auth.isSystemAdmin" class="admin-badge ml-2">系统管理员</span>
          <span v-else-if="auth.isAdmin" class="admin-badge ml-2">管理员</span>
        </p>
        <div class="mt-4 flex flex-wrap gap-2">
          <RouterLink
            :to="redirectTo"
            data-slot="button"
            :class="buttonVariants({ variant: 'default', size: 'lg' })"
            >继续</RouterLink
          >
          <Button type="button" variant="outline" size="lg" @click="auth.logout()">
            退出登录
          </Button>
        </div>
      </template>

      <Tabs v-else v-model="activeTab" class="gap-4">
        <h1 class="text-base font-semibold">登录</h1>

        <TabsList class="w-full">
          <TabsTrigger value="sso">SSO 登录</TabsTrigger>
          <TabsTrigger v-if="caps?.admin_login" value="admin">管理员登录</TabsTrigger>
          <TabsTrigger v-if="caps?.dev_login" value="dev">快速登录</TabsTrigger>
        </TabsList>

        <TabsContent value="sso" class="flex flex-col gap-3">
          <textarea
            v-model="token"
            class="field-textarea"
            rows="4"
            placeholder="粘贴 SSO 签发的 JWT"
          ></textarea>
          <Button
            type="button"
            class="w-full"
            :disabled="submitting"
            variant="default"
            size="lg"
            @click="loginWithSso"
          >
            <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
            <IconLogin v-else :size="16" :stroke-width="2" />
            使用 SSO token 登录
          </Button>
        </TabsContent>

        <TabsContent v-if="caps?.admin_login" value="admin" class="flex flex-col gap-3">
          <label class="field">
            <span class="field-label">管理员邮箱</span>
            <Input v-model="adminEmail" type="email" maxlength="320" />
          </label>
          <label class="field">
            <span class="field-label">密码</span>
            <Input v-model="adminPassword" type="password" maxlength="128" />
          </label>
          <label class="field">
            <span class="field-label">显示名（可选）</span>
            <Input v-model="adminName" maxlength="128" />
          </label>
          <Button
            type="button"
            class="w-full"
            :disabled="submitting"
            variant="default"
            size="lg"
            @click="loginAsAdmin"
          >
            <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
            进入管理员后台
          </Button>
        </TabsContent>

        <TabsContent v-if="caps?.dev_login" value="dev" class="flex flex-col gap-3">
          <label class="field">
            <span class="field-label">邮箱</span>
            <Input v-model="email" type="email" maxlength="320" />
          </label>
          <label class="field">
            <span class="field-label">显示名（可选）</span>
            <Input v-model="name" maxlength="128" />
          </label>
          <Button
            type="button"
            class="w-full"
            :disabled="submitting"
            variant="outline"
            size="lg"
            @click="loginAsDev"
          >
            <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
            快速登录
          </Button>
        </TabsContent>
      </Tabs>

      <p v-if="error" class="inline-error mt-4">{{ error }}</p>
    </div>
  </div>
</template>
