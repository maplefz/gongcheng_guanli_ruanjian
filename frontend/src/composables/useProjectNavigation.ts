import { computed, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { useHierarchyStore } from '../stores/hierarchy';
import { useProjectStore } from '../stores/project';

/** 层级选中项：URL 中 p/u/d/c 四段解析结果，未写/非法一律为 null。 */
interface RouteSelection {
  projectId: number | null;
  unitId: number | null;
  divisionId: number | null;
  cellId: number | null;
}

/** 段值必须是非空整数，否则视为未选中（路由只允许逐级出现的路径匹配）。 */
function toId(raw: unknown): number | null {
  if (Array.isArray(raw) || raw === undefined || raw === null || raw === '') return null;
  const value = Number(raw);
  return Number.isInteger(value) ? value : null;
}

/**
 * 工程层级导航 + 数据同步（工作台与所有项目级独立页面共用）。
 *
 * 职责：
 * 1. 把 URL 解析成选中项，并派生「生效项目 / 生效单位」；
 * 2. URL 变化时驱动 hierarchy store 加载单位、分部（同一份数据只请求一次）；
 * 3. 提供各级跳转，保证所有层级切换都落成 URL。
 *
 * 注意：`effectiveProjectId` 必须是**派生值**，禁止用 watch 回写（PRD §8.2）。
 */
export function useProjectNavigation() {
  const route = useRoute();
  const router = useRouter();
  const projectStore = useProjectStore();
  const hierarchy = useHierarchyStore();

  /** URL → 层级选中项（缺一级 / 段值非法即 null，与「解析失败即空选中」一致）。 */
  const selection = computed<RouteSelection>(() => ({
    projectId: toId(route.params.projectId),
    unitId: toId(route.params.unitId),
    divisionId: toId(route.params.divisionId),
    cellId: toId(route.params.cellId),
  }));

  const projectId = computed(() => selection.value.projectId);
  const unitId = computed(() => selection.value.unitId);
  const divisionId = computed(() => selection.value.divisionId);
  const cellId = computed(() => selection.value.cellId);

  /** 生效项目：URL 有就用 URL（新建项目后立刻生效），否则用「默认项目」，再否则列表第一个。 */
  const effectiveProjectId = computed(() => {
    if (selection.value.projectId !== null) return selection.value.projectId;
    return projectStore.defaultProject?.id ?? projectStore.projects[0]?.id ?? null;
  });

  /**
   * 生效单位 / 分部：小工具、设置页的 URL 里没有 u/d 段，
   * 用最近一次选中的层级补上，保证侧栏仍能展开分部、返回时回到原位。
   */
  const effectiveUnitId = computed(() => selection.value.unitId ?? hierarchy.lastUnitId);
  const effectiveDivisionId = computed(
    () => selection.value.divisionId ?? hierarchy.lastDivisionId,
  );

  // 记住最近层级（只写 store，不参与 URL）
  watch(
    [unitId, divisionId],
    ([nextUnitId, nextDivisionId]) => hierarchy.rememberSelection(nextUnitId, nextDivisionId),
    { immediate: true },
  );

  // URL → 数据同步：项目变了拉单位，单位变了拉分部（store 内部已做去重）
  watch(effectiveProjectId, (id) => hierarchy.loadUnits(id), { immediate: true });
  watch(effectiveUnitId, (id) => hierarchy.loadDivisions(id), { immediate: true });

  const isToolsPage = computed(() => route.name === 'tools');
  const isConstructionLogsPage = computed(() => route.name === 'construction-logs');
  const isTestBlocksPage = computed(() => route.name === 'testblocks');
  const isInspectionsPage = computed(() => route.name === 'inspections');
  const isSettingsPage = computed(() => route.name === 'settings');

  const goToProject = (targetProjectId: number | null, replace = false) => {
    if (targetProjectId === null) {
      const root = { name: 'workbench-root' as const };
      return replace ? router.replace(root) : router.push(root);
    }
    // 在项目级独立页面（小工具 / 施工日志 / 试块记录 / 送检管理 / 设置）切项目时留在同类页面
    const name = isToolsPage.value
      ? ('tools' as const)
      : isConstructionLogsPage.value
        ? ('construction-logs' as const)
        : isTestBlocksPage.value
          ? ('testblocks' as const)
          : isInspectionsPage.value
            ? ('inspections' as const)
            : isSettingsPage.value
              ? ('settings' as const)
              : ('workbench-project' as const);
    const target = { name, params: { projectId: String(targetProjectId) } };
    return replace ? router.replace(target) : router.push(target);
  };

  const goToUnit = (targetUnitId: number | null) => {
    const pid = effectiveProjectId.value;
    if (pid === null) return;
    if (targetUnitId === null) {
      router.push({ name: 'workbench-project', params: { projectId: String(pid) } });
      return;
    }
    router.push({
      name: 'workbench-unit',
      params: { projectId: String(pid), unitId: String(targetUnitId) },
    });
  };

  const goToDivision = (targetDivisionId: number | null) => {
    const pid = effectiveProjectId.value;
    const uid = effectiveUnitId.value;
    if (pid === null || uid === null) return;
    if (targetDivisionId === null) {
      router.push({
        name: 'workbench-unit',
        params: { projectId: String(pid), unitId: String(uid) },
      });
      return;
    }
    router.push({
      name: 'workbench-division',
      params: {
        projectId: String(pid),
        unitId: String(uid),
        divisionId: String(targetDivisionId),
      },
    });
  };

  const goToCell = (targetCellId: number | null) => {
    const pid = effectiveProjectId.value;
    const uid = effectiveUnitId.value;
    const did = effectiveDivisionId.value;
    if (pid === null || uid === null || did === null) return;
    if (targetCellId === null) {
      router.push({
        name: 'workbench-division',
        params: { projectId: String(pid), unitId: String(uid), divisionId: String(did) },
      });
      return;
    }
    router.push({
      name: 'workbench-cell',
      params: {
        projectId: String(pid),
        unitId: String(uid),
        divisionId: String(did),
        cellId: String(targetCellId),
      },
    });
  };

  const goToTools = () => {
    const pid = effectiveProjectId.value;
    if (pid === null) return;
    router.push({ name: 'tools', params: { projectId: String(pid) } });
  };

  const goToConstructionLogs = () => {
    const pid = effectiveProjectId.value;
    if (pid === null) return;
    router.push({ name: 'construction-logs', params: { projectId: String(pid) } });
  };

  const goToTestBlocks = () => {
    const pid = effectiveProjectId.value;
    if (pid === null) return;
    router.push({ name: 'testblocks', params: { projectId: String(pid) } });
  };

  const goToInspections = () => {
    const pid = effectiveProjectId.value;
    if (pid === null) return;
    router.push({ name: 'inspections', params: { projectId: String(pid) } });
  };

  const goToSettings = () => {
    const pid = effectiveProjectId.value;
    if (pid === null) return;
    router.push({ name: 'settings', params: { projectId: String(pid) } });
  };

  /** 从项目级独立页面回到工作台：尽量回到离开前的层级。 */
  const goToWorkbench = () => {
    const pid = effectiveProjectId.value;
    if (pid === null) {
      router.push({ name: 'workbench-root' });
      return;
    }
    const uid = hierarchy.lastUnitId;
    const did = hierarchy.lastDivisionId;
    if (uid !== null && did !== null) {
      router.push({
        name: 'workbench-division',
        params: { projectId: String(pid), unitId: String(uid), divisionId: String(did) },
      });
      return;
    }
    if (uid !== null) {
      router.push({
        name: 'workbench-unit',
        params: { projectId: String(pid), unitId: String(uid) },
      });
      return;
    }
    router.push({ name: 'workbench-project', params: { projectId: String(pid) } });
  };

  return {
    // 原始选中（严格来自 URL）
    projectId,
    unitId,
    divisionId,
    cellId,
    // 派生选中（无 u/d 段时用最近记忆补位）
    effectiveProjectId,
    effectiveUnitId,
    effectiveDivisionId,
    isToolsPage,
    isConstructionLogsPage,
    isTestBlocksPage,
    isInspectionsPage,
    isSettingsPage,
    hierarchy,
    // 导航
    goToProject,
    goToUnit,
    goToDivision,
    goToCell,
    goToTools,
    goToConstructionLogs,
    goToTestBlocks,
    goToInspections,
    goToSettings,
    goToWorkbench,
  };
}
