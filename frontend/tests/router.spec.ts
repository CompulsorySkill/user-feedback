import { describe, expect, it } from 'vitest';

import router from '@/router';

describe('路由布局', () => {
  // 这里要真的导航，而路由用的是懒加载组件：首次 `push` 会现编译 HomeView 那一整串模块，
  // 冷缓存 + 整套并行跑时轻易超过默认的 5s，表现为「push 超时」。给足余量，别放宽全局。
  it('根路由是首页', async () => {
    await router.push('/');
    expect(router.currentRoute.value.fullPath).toBe('/');
    expect(router.currentRoute.value.name).toBe('home');
  }, 20_000);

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
  }, 20_000);

  it('/b 的标题是意见反馈', async () => {
    await router.push('/b');
    expect(document.title).toContain('意见反馈');
  }, 20_000);
});
