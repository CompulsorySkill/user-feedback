import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

// vitest 的 root 就是 frontend/，避免依赖 import.meta.url 在 jsdom 下的表现。
const read = (relative: string) => readFileSync(resolve(process.cwd(), relative), 'utf8');

const styleCss = read('src/style.css');
const indexHtml = read('index.html');
const scrollbarsCss = read('src/styles/scrollbars.css');

describe('样式基线', () => {
  // 字体自托管是硬规则（AGENTS.md §5.2）。shadcn-vue 的 `add` 会按 components.json
  // 里的 font / fontHeading 往 style.css 注入 Google Fonts @import，这里拦住回潮。
  it('不引用外部字体（fonts.googleapis.com / @import url()）', () => {
    expect(styleCss).not.toContain('fonts.googleapis.com');
    expect(styleCss).not.toContain('@import url(');
  });

  it('components.json 不配字体，避免 add 再次注入字体 @import', () => {
    const config = JSON.parse(read('components.json')) as Record<string, unknown>;
    expect(config).not.toHaveProperty('font');
    expect(config).not.toHaveProperty('fontHeading');
  });

  it('图表色板 --chart-1..5 在浅色与深色下都齐备', () => {
    const occurrences = (token: string) => styleCss.split(new RegExp(`${token}:`, 'g')).length - 1;
    for (let index = 1; index <= 5; index += 1) {
      expect(occurrences(`--chart-${index}`)).toBe(2);
    }
  });

  it('cn-font-heading 由样式层提供，而不是引用不存在的字体族', () => {
    expect(styleCss).toContain('@utility cn-font-heading');
    // 全站只有一个字体族，标题不引第二个。
    expect(styleCss).not.toContain('--font-heading:');
  });
});

describe('覆盖式滚动条基线', () => {
  // 初始化有几毫秒延迟，这期间原生滚动条还可见；两个属性能在样式层先把它藏掉。
  it('index.html 的 html 与 body 都带 data-overlayscrollbars-initialize', () => {
    expect(indexHtml).toMatch(/<html[^>]*data-overlayscrollbars-initialize/);
    expect(indexHtml).toMatch(/<body[^>]*data-overlayscrollbars-initialize/);
  });

  // 颜色只有一个真源（style.css 的 token），深色模式靠 token 翻转。
  it('滚动条主题只引用 token，不写死颜色', () => {
    expect(scrollbarsCss).not.toMatch(/#[0-9a-f]{3,8}(?![\w-])/i);
    expect(scrollbarsCss).not.toMatch(/\b(rgba?|hsla?)\(/);
  });

  // 覆盖式不占宽度，再留槽位会在右侧多出一条死白边。
  it('页面不再用 scrollbar-gutter 预留滚动条槽位', () => {
    expect(styleCss).not.toContain('scrollbar-gutter');
  });
});
