import { createApp } from 'vue';
import { createPinia } from 'pinia';
import 'tdesign-vue-next/es/style/index.css';
import './styles/index.css';
import App from './App.vue';
import router from './router';

// TDesign 组件由 unplugin-vue-components 按需自动注册（见 vite.config.ts），
// 这里不再 app.use(TDesign) 整包引入。
createApp(App).use(createPinia()).use(router).mount('#app');
