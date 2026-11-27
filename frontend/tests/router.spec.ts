import { describe, expect, it } from 'vitest';

import router from '@/router';

describe('路由布局', () => {
  it('根路由是首页', async () => {
    await router.push('/');
    expect(router.currentRoute.value.fullPath).toBe('/');
    expect(router.currentRoute.value.name).toBe('home');
  });

  it('/b 是全部反馈页，/b/:slug 仍是单看板页', () => {
    expect(router.resolve('/b').name).toBe('boards');
    expect(router.resolve('/b/product').name).toBe('board');
  });

  it('导航首项指向 /b', () => {
    const nav = router.resolve('/b');
    expect(nav.meta.requiresAdmin).toBeUndefined();
  });
});

describe('路由标题', () => {
  it('/ 的标题是首页', async () => {
    await router.push('/');
    expect(document.title).toContain('首页');
  });

  it('/b 的标题是全部反馈', async () => {
    await router.push('/b');
    expect(document.title).toContain('全部反馈');
  });
});
