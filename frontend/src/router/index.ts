import { createRouter, createWebHistory } from 'vue-router';

import { appBase } from '@/config/base';
import { site } from '@/config/site';
import { useAuthStore } from '@/stores/auth';

const router = createRouter({
  history: createWebHistory(appBase() || '/'),
  routes: [
    {
      path: '/',
      name: 'home',
      component: () => import('@/views/HomeView.vue'),
    },
    {
      path: '/b',
      name: 'boards',
      component: () => import('@/views/AllPostsView.vue'),
    },
    {
      path: '/b/:slug',
      name: 'board',
      component: () => import('@/views/BoardView.vue'),
    },
    {
      path: '/new',
      name: 'new-post',
      component: () => import('@/views/NewPostView.vue'),
    },
    {
      path: '/b/:slug/new',
      name: 'new-post-board',
      component: () => import('@/views/NewPostView.vue'),
    },
    {
      path: '/post/:id',
      name: 'post',
      component: () => import('@/views/PostDetailView.vue'),
    },
    {
      path: '/post/:id/edit',
      name: 'post-edit',
      component: () => import('@/views/EditPostView.vue'),
    },
    {
      path: '/admin/boards',
      name: 'admin-boards',
      component: () => import('@/views/AdminBoardsView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/admin/tags',
      name: 'admin-tags',
      component: () => import('@/views/AdminTagsView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/admin/users',
      name: 'admin-users',
      component: () => import('@/views/AdminUsersView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/roadmap',
      name: 'roadmap',
      component: () => import('@/views/RoadmapView.vue'),
    },
    {
      path: '/roadmap/:id',
      name: 'roadmap-detail',
      component: () => import('@/views/RoadmapDetailView.vue'),
    },
    {
      path: '/admin/roadmap',
      name: 'admin-roadmap',
      component: () => import('@/views/AdminRoadmapView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/admin/roadmap/new',
      name: 'admin-roadmap-new',
      component: () => import('@/views/AdminRoadmapEditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/admin/roadmap/:id',
      name: 'admin-roadmap-edit',
      component: () => import('@/views/AdminRoadmapEditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/admin/stats',
      name: 'admin-stats',
      component: () => import('@/views/AdminStatsView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/admin/audit',
      name: 'admin-audit',
      component: () => import('@/views/AdminAuditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
    },
    {
      path: '/announcements',
      name: 'announcements',
      component: () => import('@/views/AnnouncementListView.vue'),
    },
    {
      path: '/announcements/:id',
      name: 'announcement-detail',
      component: () => import('@/views/AnnouncementDetailView.vue'),
    },
    {
      path: '/announcements/new',
      name: 'announcement-new',
      component: () => import('@/views/AnnouncementEditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/announcements/:id/edit',
      name: 'announcement-edit',
      component: () => import('@/views/AnnouncementEditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/changelog',
      name: 'changelog',
      component: () => import('@/views/ChangelogListView.vue'),
    },
    {
      path: '/changelog/:id',
      name: 'changelog-detail',
      component: () => import('@/views/ChangelogDetailView.vue'),
    },
    {
      path: '/changelog/new',
      name: 'changelog-new',
      component: () => import('@/views/ChangelogEditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/changelog/:id/edit',
      name: 'changelog-edit',
      component: () => import('@/views/ChangelogEditView.vue'),
      meta: { requiresAdmin: true },
    },
    {
      path: '/404',
      name: 'not-found',
      component: () => import('@/views/NotFoundView.vue'),
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/404',
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
});

// 管理员入口对非管理员返回 404，避免暴露管理功能存在。
router.beforeEach(async (to) => {
  if (!to.meta.requiresAdmin) return true;
  const auth = useAuthStore();
  if (!auth.me) await auth.hydrate();
  if (!auth.isAdmin) return { name: 'not-found' };
  return true;
});

router.afterEach((to) => {
  const titles: Record<string, string> = {
    home: '首页',
    boards: '意见反馈',
    board: '看板',
    'new-post': '发布反馈',
    'new-post-board': '发布反馈',
    post: '反馈详情',
    'post-edit': '编辑反馈',
    'admin-boards': '看板管理',
    'admin-tags': '标签管理',
    'admin-users': '用户管理',
    'admin-stats': '数据统计',
    'admin-audit': '审计日志',
    login: '登录',
    changelog: '更新日志',
    'changelog-detail': '更新日志',
    announcements: '站内公告',
    'announcement-detail': '站内公告',
    'announcement-new': '新建公告',
    'announcement-edit': '编辑公告',
    'changelog-new': '新建更新日志',
    'changelog-edit': '编辑更新日志',
    'not-found': '页面不存在',
  };
  const label = typeof to.name === 'string' ? titles[to.name] : undefined;
  document.title = label ? `${label} · ${site.name}` : site.name;
});

export default router;
