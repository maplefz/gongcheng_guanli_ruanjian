<script setup lang="ts">
import { onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import AppHeader from '../components/AppHeader.vue';
import { useProjectStore } from '../stores/project';

/**
 * 应用外壳：全局顶栏 + 内容区（工作台 / 小工具 / 试块记录 / 设置四页共用）。
 *
 * 启动时若停在根路径（`/`，没有项目段）且设置了「默认项目」，直接跳到该项目，
 * 免去每次运行都手动切换。其它路径（含刷新时的深链接）保持不动。
 */
const projectStore = useProjectStore();
const route = useRoute();
const router = useRouter();

onMounted(async () => {
  if (projectStore.projects.length === 0) await projectStore.loadProjects();
  if (route.name !== 'workbench-root') return;
  const defaultProject = projectStore.defaultProject;
  if (!defaultProject) return;
  router.replace({
    name: 'workbench-project',
    params: { projectId: String(defaultProject.id) },
  });
});
</script>

<template>
  <t-layout class="app-shell">
    <t-header class="app-header">
      <!-- 全局顶栏：项目切换 + 项目级操作，三页共用 -->
      <AppHeader />
    </t-header>
    <t-content class="app-shell__content">
      <slot />
    </t-content>
  </t-layout>
</template>
