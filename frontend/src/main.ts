import { OverlayScrollbars } from 'overlayscrollbars';
import { createPinia } from 'pinia';
import { ConfigProvider } from 'reka-ui';
import { createApp, h } from 'vue';

import App from './App.vue';
import { loadSiteName } from './config/site';
import router from './router';

import './style.css';
import './styles/scrollbars.css';
import './styles/write-path.css';
import './styles/typography.css';
import './styles/tags.css';
import './styles/audit.css';
import './styles/admin.css';
import './styles/attachments.css';

// 页面级滚动交给覆盖式滚动条（主题见 styles/scrollbars.css）。出问题把这一行调用删掉
// 即可回退原生滚动条；index.html 上的 data-overlayscrollbars-initialize 只负责防闪烁。
function initOverlayScrollbars(): void {
  OverlayScrollbars(document.body, {
    scrollbars: {
      theme: 'os-theme-feedback',
      autoHide: 'leave',
      autoHideDelay: 400,
      clickScroll: false,
      dragScroll: true,
    },
  });
}

async function bootstrap(): Promise<void> {
  // 先接管再挂载：viewport 包装就位后首帧不会因为重排而跳一下。
  initOverlayScrollbars();
  await loadSiteName();
  // reka-ui 的 useId 需要 ConfigProvider 上下文；shadcn 的图表 tooltip
  // （componentToString → useId）在它的外面调用会直接抛错，图表 tooltip 变空白。
  const root = () => h(ConfigProvider, null, { default: () => h(App) });
  createApp(root).use(createPinia()).use(router).mount('#app');
}

void bootstrap();
