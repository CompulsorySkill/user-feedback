import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

// 空态已经统一到 `@/components/ui/empty`（`EmptyState.vue` 是它的薄包装）。
// 这些手写 class 已从样式表删除，留着引用就是死代码——守卫住，避免下一个页面又抄一份。
const DEAD = [
  'empty-state',
  'empty-icon',
  'empty-title',
  'empty-description',
  'admin-empty',
  'audit-empty',
  'comments-empty',
  'board-admin-empty',
  'post-neighbor-empty',
];

const ROOT = resolve(process.cwd(), 'src');

function files(dir: string, extensions: string[]): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return files(path, extensions);
    return extensions.some((extension) => name.endsWith(extension)) ? [path] : [];
  });
}

describe('空态统一', () => {
  it('不再引用已删除的手写空态 class', () => {
    const offenders: string[] = [];

    for (const file of files(ROOT, ['.vue', '.css'])) {
      if (file.includes(join('components', 'ui', ''))) continue;
      const source = readFileSync(file, 'utf8');
      for (const name of DEAD) {
        // 只查 class 用法（`class="…"` / CSS 选择器），注释里提到名字不算。
        const pattern = new RegExp(`(class="[^"]*\\b${name}\\b|^\\.${name}\\s*\\{)`, 'm');
        if (pattern.test(source)) offenders.push(`${file.replace(ROOT, 'src')}: ${name}`);
      }
    }

    expect(offenders).toEqual([]);
  });
});
