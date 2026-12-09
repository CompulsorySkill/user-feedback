#!/usr/bin/env node
/**
 * shadcn-vue 生成的组件里有几处与仓库规则冲突，而 `shadcn-vue add` 会整文件覆盖，
 * 手改留不住。所以改动收成这个可重放的脚本：重新拉取组件后跑一次 `pnpm ui:patch`。
 *
 * 每个补丁只有两种结果：已经应用过（跳过），或者精确应用成功。找不到目标文本时
 * **报错退出**——静默跳过等于把「registry 产物变了」藏起来，下次红在构建里才被发现。
 */
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');

/** 从 cva 的第一个字符串参数里增删 class token，不动其余内容。 */
function patchButtonVariants(source, { applied }) {
  const baseMatch = /export const buttonVariants = cva\(\s*'([^']*)'/.exec(source);
  if (!baseMatch) throw new Error('找不到 cva 的 base class 串');

  const base = baseMatch[1];
  // ghost 单独处理（见下一个补丁）：它需要一条淡边框，而不是 border-transparent。
  const VARIANT_KEYS = ['default', 'secondary', 'destructive', 'link'];
  const variantHasBorder = (key) => {
    const match = new RegExp(`\\n\\s+${key}:\\s*'([^']*)'`).exec(source);
    return Boolean(match && match[1].startsWith('border-transparent '));
  };

  if (applied()) return null;

  if (!base.split(/\s+/).includes('border-transparent')) {
    throw new Error('base class 里没有 border-transparent，与预期的未打补丁状态不符');
  }

  let next = source.replace(baseMatch[0], baseMatch[0].replace(/border-transparent\s+/, ''));
  for (const key of VARIANT_KEYS) {
    if (variantHasBorder(key)) continue;
    next = next.replace(
      new RegExp(`(\\n\\s+${key}:\\s*')(?!border-transparent )`),
      '$1border-transparent ',
    );
  }
  return next;
}

const PATCHES = [
  {
    name: 'chart: ChartLegendContent 去掉未使用的解构参数',
    file: 'src/components/ui/chart/ChartLegendContent.vue',
    // noUnusedParameters 会对 ([key, value]) 里的 value 报 TS6133，而 ui/ 不允许手改。
    applied: (source) => source.includes('map(([key]) =>'),
    apply(source) {
      const find = 'map(([key, value]) =>';
      if (!source.includes(find)) throw new Error(`找不到 ${find}，与预期不符`);
      return source.replace(find, 'map(([key]) =>');
    },
  },
  {
    name: 'button: border-transparent 从 base 下放到各 variant',
    file: 'src/components/ui/button/index.ts',
    // base 上的 border-transparent 会排在 border-border 之后，把 outline 的边框颜色盖掉。
    applied: (source) => {
      const base = /export const buttonVariants = cva\(\s*'([^']*)'/.exec(source)?.[1] ?? '';
      if (base.split(/\s+/).includes('border-transparent')) return false;
      return ['default', 'secondary', 'ghost', 'destructive', 'link'].every((key) => {
        const cls = new RegExp(`\\n\\s+${key}:\\s*'([^']*)'`).exec(source)?.[1] ?? '';
        return cls.startsWith('border-transparent ') || cls.startsWith('border-border/');
      });
    },
    apply: patchButtonVariants,
  },
  {
    name: 'button: ghost 加一条淡边框，免得看起来只是文本',
    file: 'src/components/ui/button/index.ts',
    // ghost 只有 hover 背景，静止状态与正文一模一样（"加载更多" "取消" 等看上去不像按钮）。
    // 给一条淡边框 + 保留 hover 填充，与 outline（实边框）保持层次差。
    applied: (source) =>
      /\n\s+ghost:\s*'border-border\//.test(source),
    apply(source) {
      const ghost = /(\n\s+ghost:\s*')(border-transparent )?([^']*)'/.exec(source);
      if (!ghost) throw new Error('找不到 ghost variant 的 class 串');
      return source.replace(ghost[0], `${ghost[1]}border-border/70 ${ghost[3]}'`);
    },
  },
  {
    name: "select: SelectContent 默认 position=popper、bodyLock=false",
    file: 'src/components/ui/select/SelectContent.vue',
    // item-aligned 会盖在触发器上；bodyLock 会把 body 设成 overflow: hidden，滚动条消失。
    applied: (source) =>
      source.includes("position: 'popper'") && source.includes('bodyLock: false'),
    apply(source) {
      let next = source;
      if (!next.includes("position: 'popper'")) {
        if (!next.includes("align: 'center',")) {
          throw new Error("找不到锚点 align: 'center',，与预期不符");
        }
        next = next.replace(
          "  align: 'center',",
          "    // 本地改动（重新拉取组件后需保留）：item-aligned 会盖住触发器，bodyLock 会锁掉页面滚动。\n    position: 'popper',\n    align: 'center',",
        );
      }
      if (!next.includes('bodyLock: false')) {
        if (!next.includes("position: 'popper',")) {
          throw new Error('找不到锚点 position: \'popper\',，与预期不符');
        }
        next = next.replace("position: 'popper',", "position: 'popper',\n    bodyLock: false,");
      }
      return next;
    },
  },
];

const results = [];
for (const patch of PATCHES) {
  const path = join(root, patch.file);
  let source;
  try {
    source = await readFile(path, 'utf8');
  } catch {
    results.push(`skip  ${patch.name}（文件不存在：${patch.file}）`);
    continue;
  }

  if (patch.applied(source)) {
    results.push(`ok    ${patch.name}`);
    continue;
  }

  let next;
  try {
    next = patch.apply(source, { applied: () => patch.applied(source) });
  } catch (error) {
    console.error(`\n[ui:patch] ${patch.file}\n  未能应用：${patch.name}\n  ${error.message}\n` +
      '  → registry 产物变了，请人工对一遍后更新 scripts/patch-shadcn-ui.mjs。\n');
    process.exit(1);
  }

  if (!next || next === source) {
    console.error(`[ui:patch] ${patch.file}：补丁没有产生改动（${patch.name}），请人工确认。`);
    process.exit(1);
  }

  const { writeFile } = await import('node:fs/promises');
  await writeFile(path, next, 'utf8');
  results.push(`patch ${patch.name}`);
}

console.log(results.join('\n'));
