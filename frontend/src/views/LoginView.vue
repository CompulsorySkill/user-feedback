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

const redirectTo = computed(() => {
  const raw = route.query.redirect;
  if (typeof raw !== 'string' || !raw.startsWith('/') || raw.startsWith('//')) return '/';
  return raw;
});

async function load(): Promise<void> {
  loading.value = true;
  try {
    caps.value = await getAuthCapabilities();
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

    <header class="page-header">
      <p class="eyebrow">Login</p>
      <h1>登录</h1>
      <p class="hero-lead">
        本系统通过产品侧 SSO
        跳转登录；登录后管理员可管理状态与更新日志，系统管理员还可调整他人角色。
      </p>
    </header>

    <p v-if="loading" class="loading-line">
      <IconLoader2 class="spin" :size="16" :stroke-width="2" /> 正在检查登录能力…
    </p>

    <div v-else-if="auth.isAuthenticated" class="login-card">
      <p class="login-title">
        已登录为 <strong>{{ auth.displayName }}</strong>
        <span v-if="auth.isSystemAdmin" class="admin-badge">系统管理员</span>
        <span v-else-if="auth.isAdmin" class="admin-badge">管理员</span>
      </p>
      <div class="login-actions">
        <RouterLink
          :to="redirectTo"
          data-slot="button"
          :class="buttonVariants({ variant: 'default', size: 'lg' })"
          >继续</RouterLink
        >
        <Button type="button" @click="auth.logout()" variant="outline" size="lg">退出登录</Button>
      </div>
    </div>

    <div v-else class="login-grid">
      <section class="login-card">
        <h2>SSO 跳转</h2>
        <p class="muted">
          由产品侧签发 HS256 JWT。粘贴后经 POST 换取 HttpOnly 会话，token 不会出现在 URL
          或浏览器历史中；也兼容产品侧直接跳转
          <code>/api/sso/jwt?token=…&amp;return_to=…</code>。
        </p>
        <textarea
          v-model="token"
          class="login-token"
          rows="4"
          placeholder="粘贴 SSO 签发的 JWT"
        ></textarea>
        <Button
          type="button"
          :disabled="submitting"
          @click="loginWithSso"
          variant="default"
          size="lg"
        >
          <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
          <IconLogin v-else :size="16" :stroke-width="2" />
          使用 SSO token 登录
        </Button>
      </section>

      <section v-if="caps?.admin_login" class="login-card">
        <h2>管理员登录</h2>
        <label class="field">
          <span class="field-label">管理员邮箱</span>
          <Input v-model="adminEmail" type="email" maxlength="320" />
        </label>
        <label class="field">
          <span class="field-label">密码</span>
          <Input v-model="adminPassword" type="password" maxlength="128" />
        </label>
        <label class="field">
          <span class="field-label">显示名（可选，留空将沿用账号已有昵称）</span>
          <Input v-model="adminName" maxlength="128" />
        </label>
        <Button
          type="button"
          :disabled="submitting"
          @click="loginAsAdmin"
          variant="default"
          size="lg"
        >
          <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
          进入管理员后台
        </Button>
      </section>

      <section v-if="caps?.dev_login" class="login-card">
        <h2>开发环境快速登录</h2>
        <p class="muted">
          仅 `ENVIRONMENT=development` 开启；生产环境该接口返回 404。邮箱命中 `ADMIN_EMAILS`
          时为系统管理员，其余邮箱按数据库角色登录。
        </p>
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
          :disabled="submitting"
          @click="loginAsDev"
          variant="outline"
          size="lg"
        >
          <IconLoader2 v-if="submitting" class="spin" :size="16" :stroke-width="2" />
          快速登录
        </Button>
      </section>
    </div>

    <p v-if="error" class="inline-error login-error">{{ error }}</p>
  </div>
</template>
