import { useEventListener } from '@vueuse/core';

/**
 * 身份变化（登录 / 退出 / 会话续期）后重新拉取身份相关的数据。
 *
 * 列表、看板与首页的内容都会按 `view` 阈值过滤，换身份后不重拉就会看到上一个身份的
 * 数据——这正是「退出登录后仍能看到管理员专属看板」那类问题的成因，所以统一用事件
 * 而不是各页面自己比对 store。
 */
export function useReloadOnIdentityChange(reload: () => void): void {
  useEventListener(window, 'feedback:auth-changed', reload);
}
