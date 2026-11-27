import { defineStore } from 'pinia';
import { computed, ref } from 'vue';

import { getMe, logoutSession, refreshSession, type AuthMe, type AuthUser } from '@/api/auth';

export const useAuthStore = defineStore('auth', () => {
  const me = ref<AuthMe | null>(null);
  const loading = ref(false);

  /** 身份变了就广播：列表 / 看板 / 首页的数据按身份过滤，不重拉会看到上一个身份的内容。 */
  function announceIdentityChange(): void {
    window.dispatchEvent(new Event('feedback:auth-changed'));
  }

  const user = computed<AuthUser | null>(() => me.value?.user ?? null);
  const isAuthenticated = computed(() => Boolean(me.value?.authenticated));
  const isAdmin = computed(() => Boolean(me.value?.is_admin));
  const isSystemAdmin = computed(() => Boolean(me.value?.is_system_admin));
  const isAnonymous = computed(() => Boolean(me.value?.is_anonymous));
  const displayName = computed(
    () => user.value?.display_name?.trim() || user.value?.email || '用户',
  );

  async function hydrate(): Promise<void> {
    loading.value = true;
    const before = me.value?.user?.id ?? null;
    try {
      me.value = await getMe();
    } catch {
      me.value = null;
    } finally {
      loading.value = false;
    }
    if ((me.value?.user?.id ?? null) !== before) announceIdentityChange();
  }

  async function refresh(): Promise<boolean> {
    try {
      me.value = await refreshSession();
      return Boolean(me.value.authenticated);
    } catch {
      return false;
    }
  }

  async function logout(): Promise<void> {
    try {
      await logoutSession();
    } finally {
      me.value = null;
      announceIdentityChange();
    }
  }

  return {
    me,
    loading,
    user,
    isAuthenticated,
    isAdmin,
    isSystemAdmin,
    isAnonymous,
    displayName,
    hydrate,
    refresh,
    logout,
  };
});
