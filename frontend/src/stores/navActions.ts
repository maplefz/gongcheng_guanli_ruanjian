import { defineStore } from 'pinia';
import { ref } from 'vue';

/** 侧栏顶部三个操作：单位管理、新建分部、分部管理。 */
export type NavAction = 'manage-unit' | 'create-division' | 'manage-division';

/**
 * 侧栏操作 → 工作台页面的信号。
 *
 * 侧栏现在由 PageLayout 统一渲染，而这三个按钮要打开的弹窗/表单属于工作台页面，
 * 所以用「计数器信号」把点击转出去（与 hierarchy.importVersion 同一套做法）：
 * 侧栏 request() 自增，工作台 watch 到变化再打开对应弹窗，布局与页面互不持有对方状态。
 */
export const useNavActionsStore = defineStore('navActions', () => {
  const counters = ref<Record<NavAction, number>>({
    'manage-unit': 0,
    'create-division': 0,
    'manage-division': 0,
  });

  const request = (action: NavAction) => {
    counters.value[action] += 1;
  };

  return { counters, request };
});
