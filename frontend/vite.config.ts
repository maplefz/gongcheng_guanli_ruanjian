import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import Components from 'unplugin-vue-components/vite';
import { TDesignResolver } from 'unplugin-vue-components/resolvers';

export default defineConfig({
  plugins: [
    vue(),
    // TDesign 组件按需注册：模板里写 <t-button> / <t-dialog> 时自动引入对应组件，
    // 不再在 main.ts 里 app.use(TDesign) 整包注册，未使用的组件会被 tree-shaking 掉。
    // importStyle 关闭：样式仍由 main.ts 引入的全局 index.css 提供，避免为了按需样式引入 less。
    Components({
      resolvers: [TDesignResolver({ library: 'vue-next', importStyle: false })],
      dts: 'src/components.d.ts',
    }),
  ],
  server: {
    host: '127.0.0.1',
    port: 8131,
    strictPort: true,
    proxy: {
      // 开发期把 /api 代理到 FastAPI，避免跨域
      '/api': {
        target: 'http://127.0.0.1:61731',
        changeOrigin: true,
      },
    },
  },
  build: {
    // TDesign 是单一强耦合组件库：按组件/子包再拆会触发 circular chunk，
    // 或破坏 tree-shaking 反而变大（实测拆 icons 后 528KB → 666KB）。
    // 按需引入后其核心 chunk 约 757KB（gzip 191KB），已是当前组件组合的下限。
    // 本程序为本地桌面运行（127.0.0.1 加载，无网络传输成本），故把告警线设为 800KB。
    chunkSizeWarningLimit: 800,
    rollupOptions: {
      output: {
        // 只按「领域」拆：业务代码 / Vue 生态 / TDesign / 其余第三方。
        // 升级业务代码时 vendor 仍能命中浏览器缓存。
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined;
          if (id.includes('tdesign')) return 'vendor-tdesign';
          if (
            id.includes('vue-router') ||
            id.includes('pinia') ||
            id.includes('@vue') ||
            id.includes('/vue/')
          ) {
            return 'vendor-vue';
          }
          return 'vendor';
        },
      },
    },
  },
});
