import { defineStore } from 'pinia';
import { ref } from 'vue';

import { listDivisions, listUnits } from '../api/hierarchy';
import type { Division, Unit } from '../types';

/**
 * 层级列表的共享缓存：单位工程 + 分部工程。
 *
 * 为什么放在 store 而不是页面里：
 * 左侧导航在「工作台 / 小工具 / 设置」三个页面都要显示，若由某个页面独占请求，
 * 其他页面就既拿不到数据、又会重复请求。放在共享层后只有一个数据源头。
 *
 * 边界：**只存列表，不存选中态**。选中项始终由 URL 决定（PRD §8.2）。
 */
export const useHierarchyStore = defineStore('hierarchy', () => {
  const units = ref<Unit[]>([]);
  const divisions = ref<Division[]>([]);

  const unitsLoading = ref(false);
  const divisionsLoading = ref(false);
  const unitsError = ref<string | null>(null);
  const divisionsError = ref<string | null>(null);

  /** 已成功加载的数据归属：用来判断「当前 URL 对应的列表是否已就绪」。 */
  const unitsLoadedFor = ref<number | null>(null);
  const divisionsLoadedFor = ref<number | null>(null);

  /**
   * 最近一次选中的单位 / 分部（不进 URL）。
   * 小工具、设置页的 URL 里没有 u/d 段，靠它继续在侧栏展开分部，
   * 并且「返回工作台」可以回到上次的位置。
   */
  const lastUnitId = ref<number | null>(null);
  const lastDivisionId = ref<number | null>(null);

  /**
   * 项目划分导入完成的信号。
   * 导入入口在全局顶栏，但「单元工程」列表属于工作台页面私有数据，
   * 页面 watch 这个计数器自行刷新即可，避免顶栏去操作页面状态。
   */
  const importVersion = ref(0);
  const notifyImported = () => {
    importVersion.value += 1;
  };

  // 正在请求中的归属，避免同一份数据被并发重复请求（导航与页面可能同时触发）。
  let unitsPending: number | null = null;
  let divisionsPending: number | null = null;

  const clearUnits = () => {
    units.value = [];
    unitsLoadedFor.value = null;
    unitsError.value = null;
    unitsLoading.value = false;
    lastUnitId.value = null;
    lastDivisionId.value = null;
    clearDivisions();
  };

  const clearDivisions = () => {
    divisions.value = [];
    divisionsLoadedFor.value = null;
    divisionsError.value = null;
    divisionsLoading.value = false;
    lastDivisionId.value = null;
  };

  /**
   * 加载某个项目的单位工程。
   * @param force 强制刷新（新建 / 删除 / 批量保存后调用），否则同项目不会重复请求
   */
  const loadUnits = async (projectId: number | null, force = false) => {
    if (projectId === null) {
      clearUnits();
      return;
    }
    if (!force) {
      if (unitsLoadedFor.value === projectId) return;
      if (unitsPending === projectId) return;
    }

    // 换项目：旧项目的单位/分部记忆必须清掉，否则会拿旧 unitId 去请求新项目
    if (unitsLoadedFor.value !== projectId && unitsPending !== projectId) {
      units.value = [];
      lastUnitId.value = null;
      lastDivisionId.value = null;
      clearDivisions();
    }

    unitsPending = projectId;
    unitsLoading.value = true;
    unitsError.value = null;
    try {
      units.value = await listUnits(projectId);
      unitsLoadedFor.value = projectId;
    } catch (err) {
      unitsError.value = (err as Error).message;
      // 失败不标记已加载：上层据此不会把「网络错误」误判成「id 不存在」而回落
      unitsLoadedFor.value = null;
    } finally {
      if (unitsPending === projectId) unitsPending = null;
      unitsLoading.value = false;
    }
  };

  /** 加载某个单位下的分部工程。 */
  const loadDivisions = async (unitId: number | null, force = false) => {
    if (unitId === null) {
      clearDivisions();
      return;
    }
    if (!force) {
      if (divisionsLoadedFor.value === unitId) return;
      if (divisionsPending === unitId) return;
    }
    if (divisionsLoadedFor.value !== unitId && divisionsPending !== unitId) {
      divisions.value = [];
      lastDivisionId.value = null;
    }

    divisionsPending = unitId;
    divisionsLoading.value = true;
    divisionsError.value = null;
    try {
      divisions.value = await listDivisions(unitId);
      divisionsLoadedFor.value = unitId;
    } catch (err) {
      divisionsError.value = (err as Error).message;
      divisionsLoadedFor.value = null;
    } finally {
      if (divisionsPending === unitId) divisionsPending = null;
      divisionsLoading.value = false;
    }
  };

  /** 记住当前选中的层级，供没有 u/d 段的页面（小工具 / 设置）继续展示分部。 */
  const rememberSelection = (unitId: number | null, divisionId: number | null) => {
    if (unitId !== null) lastUnitId.value = unitId;
    if (divisionId !== null) lastDivisionId.value = divisionId;
    if (unitId === null && divisionId === null) lastDivisionId.value = null;
  };

  const reset = () => {
    clearUnits();
  };

  return {
    units,
    divisions,
    unitsLoading,
    divisionsLoading,
    unitsError,
    divisionsError,
    unitsLoadedFor,
    divisionsLoadedFor,
    lastUnitId,
    lastDivisionId,
    importVersion,
    notifyImported,
    loadUnits,
    loadDivisions,
    rememberSelection,
    reset,
  };
});
