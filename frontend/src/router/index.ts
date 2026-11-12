import { createRouter, createWebHistory } from 'vue-router';
import type { RouteRecordRaw } from 'vue-router';

import PageLayout from '../layouts/PageLayout.vue';
import WorkbenchView from '../views/WorkbenchView.vue';
import ToolsView from '../views/ToolsView.vue';
import SettingsView from '../views/SettingsView.vue';
import TestBlocksView from '../views/TestBlocksView.vue';
import InspectionsView from '../views/InspectionsView.vue';
import ConstructionLogsView from '../views/ConstructionLogsView.vue';

/**
 * 路由 = 层级选中（PRD §8.1 / §10）：/p/:projectId/u/:unitId/d/:divisionId/c/:cellId
 * 必须逐级出现，缺一级即停止解析；「小工具」「施工日志」「送检管理」「试块记录」「设置」
 * 是独立于层级的页面。
 * 命名路由用于构造跳转（params 由路由保证完整）。
 *
 * 所有页面都是 PageLayout 的子路由：顶栏、左侧导航、内容区只铺一次，
 * 页面组件只负责自己的内容。元信息 `navActions: true` 表示侧栏显示层级管理按钮（仅工作台）。
 */
const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: PageLayout,
    children: [
      {
        path: '',
        name: 'workbench-root',
        component: WorkbenchView,
        meta: { navActions: true },
      },
      {
        path: 'p/:projectId',
        name: 'workbench-project',
        component: WorkbenchView,
        meta: { navActions: true },
      },
      {
        path: 'p/:projectId/u/:unitId',
        name: 'workbench-unit',
        component: WorkbenchView,
        meta: { navActions: true },
      },
      {
        path: 'p/:projectId/u/:unitId/d/:divisionId',
        name: 'workbench-division',
        component: WorkbenchView,
        meta: { navActions: true },
      },
      {
        path: 'p/:projectId/u/:unitId/d/:divisionId/c/:cellId',
        name: 'workbench-cell',
        component: WorkbenchView,
        meta: { navActions: true },
      },
      { path: 'p/:projectId/tools', name: 'tools', component: ToolsView },
      {
        path: 'p/:projectId/construction-logs',
        name: 'construction-logs',
        component: ConstructionLogsView,
      },
      { path: 'p/:projectId/testblocks', name: 'testblocks', component: TestBlocksView },
      { path: 'p/:projectId/inspections', name: 'inspections', component: InspectionsView },
      { path: 'p/:projectId/settings', name: 'settings', component: SettingsView },
      {
        path: ':pathMatch(.*)*',
        name: 'not-found',
        component: WorkbenchView,
        meta: { navActions: true },
      },
    ],
  },
  { path: '/login', redirect: '/' },
];

export default createRouter({
  history: createWebHistory(),
  routes,
});
