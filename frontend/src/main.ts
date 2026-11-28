import { createPinia } from 'pinia';
import { ConfigProvider } from 'reka-ui';
import { createApp, h } from 'vue';

import App from './App.vue';
import { loadSiteName } from './config/site';
import router from './router';

import './style.css';
import './styles/write-path.css';
import './styles/typography.css';
import './styles/tags.css';
import './styles/audit.css';
import './styles/admin.css';
import './styles/attachments.css';

async function bootstrap(): Promise<void> {
  await loadSiteName();
  // reka-ui 的 useId 需要 ConfigProvider 上下文；shadcn 的图表 tooltip
  // （componentToString → useId）在它的外面调用会直接抛错，图表 tooltip 变空白。
  const root = () => h(ConfigProvider, null, { default: () => h(App) });
  createApp(root).use(createPinia()).use(router).mount('#app');
}

void bootstrap();
